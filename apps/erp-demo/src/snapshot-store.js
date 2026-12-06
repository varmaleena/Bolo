// Private, generation-checked snapshots. Never acknowledge a mutation before durable upload.
const crypto = require('crypto');
class SnapshotStore {
  constructor(bucket) { this.bucket = bucket; }
  name(tenant) {
    if (!tenant || !/^[a-zA-Z0-9_-]{1,100}$/.test(tenant)) throw Error('A valid organization is required for durable ERP storage');
    return `erp-snapshots/${crypto.createHash('sha256').update(tenant).digest('hex')}.db`;
  }
  async load(tenant) {
    const name = this.name(tenant);
    let metadata;
    try { [metadata] = await this.bucket.file(name).getMetadata(); }
    catch (error) { if (error.code === 404) return {generation: '0', data: null}; throw error; }
    // Pin the download to the metadata generation, including during rolling revisions.
    const [data] = await this.bucket.file(name, {generation: metadata.generation}).download();
    return {generation: metadata.generation, data};
  }
  async save(tenant, data, generation) {
    const file = this.bucket.file(this.name(tenant));
    try {
      await file.save(data, {resumable:false, validation:'crc32c', contentType:'application/vnd.sqlite3',
        metadata:{cacheControl:'no-store'}, preconditionOpts:{ifGenerationMatch:generation}});
    } catch (error) {
      if (error.code === 412) { const conflict = Error('ERP changed in another request. Reload before retrying.'); conflict.status = 409; throw conflict; }
      throw error;
    }
    return file.metadata.generation;
  }
}
let configured;
function snapshotStore() {
  const bucket = process.env.ERP_GCS_BUCKET;
  if (!bucket) return null;
  if (!configured) {
    const {Storage} = require('@google-cloud/storage');
    configured = new SnapshotStore(new Storage().bucket(bucket));
  }
  return configured;
}
module.exports = {SnapshotStore, snapshotStore};
