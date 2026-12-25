// Ethereum Attestation Service helper for powr.
//
// Reads one JSON request on stdin and writes one JSON reply on stdout, so the wallet key
// never appears in a command line or the environment. Commands:
//
//   new-wallet       -> { privateKey, address }
//   address          { privateKey } -> { address }
//   schema-uid       { schema } -> { schemaUid }
//   eas-version      { rpcUrl, easAddress } -> { version }
//   sign             { privateKey, chainId, easAddress, easVersion, schema, startRefUid, items[] }
//                    -> { attester, schemaUid, attestations[] }   (offline; each refers to the one before)
//   verify           { attestations[], schema } -> { results[] }  (offline)
//   balance          { rpcUrl, address } -> { wei }
//   register-schema  { privateKey, rpcUrl, registryAddress, schema } -> { txHash, schemaUid }
//   timestamp        { privateKey, rpcUrl, easAddress, uids[] } -> { txHash }
//   timestamps       { rpcUrl, easAddress, uids[] } -> { times[] }  (0 when not timestamped)

// The SDK's ES-module build imports named exports from a CommonJS dependency, which Node
// rejects; its CommonJS build works, so load that (and the same ethers instance it uses).
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const {
  EAS, NO_EXPIRATION, Offchain, OffchainAttestationVersion, SchemaEncoder, SchemaRegistry, ZERO_ADDRESS, ZERO_BYTES32,
} = require('@ethereum-attestation-service/eas-sdk');
const { ethers } = require('ethers');

const plain = (v) => JSON.parse(JSON.stringify(v, (_, x) => (typeof x === 'bigint' ? x.toString() : x)));
const offchainFor = (c) =>
  new Offchain({ address: c.easAddress, version: c.easVersion, chainId: BigInt(c.chainId) }, OffchainAttestationVersion.Version2);
const schemaUid = (schema) => SchemaRegistry.getSchemaUID(schema, ZERO_ADDRESS, true);
const hex32 = (h) => (h.startsWith('0x') ? h : '0x' + h);

const commands = {
  'new-wallet': async () => {
    const w = ethers.Wallet.createRandom();
    return { privateKey: w.privateKey, address: w.address };
  },
  address: async (r) => ({ address: new ethers.Wallet(r.privateKey).address }),
  'schema-uid': async (r) => ({ schemaUid: schemaUid(r.schema) }),
  'eas-version': async (r) => {
    const eas = new EAS(r.easAddress);
    eas.connect(new ethers.JsonRpcProvider(r.rpcUrl));
    return { version: await eas.getVersion() };
  },
  sign: async (r) => {
    const signer = new ethers.Wallet(r.privateKey);
    const offchain = offchainFor(r);
    const encoder = new SchemaEncoder(r.schema);
    const uid = schemaUid(r.schema);
    let ref = r.startRefUid || ZERO_BYTES32;
    const out = [];
    for (const item of r.items) {
      const data = encoder.encodeData([
        { name: 'sequenceNumber', value: BigInt(item.sequenceNumber), type: 'uint64' },
        { name: 'epochRoot', value: hex32(item.epochRoot), type: 'bytes32' },
        { name: 'analyzerDigest', value: hex32(item.analyzerDigest), type: 'bytes32' },
        { name: 'enrollmentDigest', value: hex32(item.enrollmentDigest), type: 'bytes32' },
      ]);
      const att = await offchain.signOffchainAttestation(
        { recipient: signer.address, expirationTime: NO_EXPIRATION, time: BigInt(item.time), revocable: true,
          schema: uid, refUID: ref, data },
        signer,
      );
      out.push({ epoch: item.epoch, uid: att.uid, refUID: ref, attestation: plain(att) });
      ref = att.uid;
    }
    return { attester: signer.address, schemaUid: uid, attestations: out };
  },
  verify: async (r) => {
    const encoder = new SchemaEncoder(r.schema);
    const results = r.attestations.map((a) => {
      const sig = a.attestation;
      const cfg = { easAddress: sig.domain.verifyingContract, easVersion: sig.domain.version, chainId: sig.domain.chainId };
      let valid = false;
      try {
        const restored = { ...sig, message: { ...sig.message, time: BigInt(sig.message.time),
          expirationTime: BigInt(sig.message.expirationTime) } };
        valid = offchainFor(cfg).verifyOffchainAttestationSignature(a.attester, restored);
      } catch (e) {
        valid = false;
      }
      const fields = Object.fromEntries(encoder.decodeData(sig.message.data).map((f) => [f.name, plain(f.value.value)]));
      return { uid: sig.uid, valid, refUID: sig.message.refUID, schema: sig.message.schema, chainId: plain(sig.domain.chainId), fields };
    });
    return { results };
  },
  balance: async (r) => ({ wei: (await new ethers.JsonRpcProvider(r.rpcUrl).getBalance(r.address)).toString() }),
  'register-schema': async (r) => {
    const signer = new ethers.Wallet(r.privateKey, new ethers.JsonRpcProvider(r.rpcUrl));
    const registry = new SchemaRegistry(r.registryAddress);
    registry.connect(signer);
    const tx = await registry.register({ schema: r.schema, resolverAddress: ZERO_ADDRESS, revocable: true });
    await tx.wait();
    return { txHash: tx.receipt?.hash ?? tx.tx?.hash ?? null, schemaUid: schemaUid(r.schema) };
  },
  timestamp: async (r) => {
    const signer = new ethers.Wallet(r.privateKey, new ethers.JsonRpcProvider(r.rpcUrl));
    const eas = new EAS(r.easAddress);
    eas.connect(signer);
    const tx = await eas.multiTimestamp(r.uids);
    await tx.wait();
    return { txHash: tx.receipt?.hash ?? tx.tx?.hash ?? null };
  },
  timestamps: async (r) => {
    const eas = new EAS(r.easAddress);
    eas.connect(new ethers.JsonRpcProvider(r.rpcUrl));
    const times = [];
    for (const uid of r.uids) times.push((await eas.getTimestamp(uid)).toString());
    return { times };
  },
};

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const request = JSON.parse(Buffer.concat(chunks).toString() || '{}');
const fn = commands[process.argv[2]];
if (!fn) {
  process.stdout.write(JSON.stringify({ error: `unknown command ${process.argv[2]}` }));
  process.exit(2);
}
try {
  process.stdout.write(JSON.stringify(await fn(request)));
} catch (e) {
  process.stdout.write(JSON.stringify({ error: String(e?.shortMessage ?? e?.message ?? e) }));
  process.exit(1);
}
