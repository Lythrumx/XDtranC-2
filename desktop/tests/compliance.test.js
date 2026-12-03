'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const {
  AUDIT_FIELDS,
  loadCompliance,
  checkSource,
  checkLibrary,
  appendAudit
} = require('../compliance');

const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'xdtranc-compliance-'));
const root = path.join(temp, 'repo');
const tiny = path.join(root, 'real-projects', 'tinyxml2');
const caravan = path.join(root, 'real-projects', 'caravan');
const demo = path.join(root, 'xdtranc', 'frontend', 'examples', 'demo');
for (const dir of [path.join(tiny, 'src'), path.join(caravan, 'src'), demo]) {
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, 'main.cpp'), 'int main(){return 0;}\n');
}
fs.writeFileSync(path.join(tiny, '.env'), 'SECRET=do-not-log\n');

const configPath = path.join(root, 'compliance.json');
fs.writeFileSync(
  configPath,
  JSON.stringify({
    schema_version: 1,
    allowed_source_roots: [
      'xdtranc/frontend/examples/demo',
      'real-projects/tinyxml2'
    ],
    approved_libraries: [
      { id: 'tinyxml2', path: 'real-projects/tinyxml2', approval_id: 'PENDING' },
      { id: 'caravan', path: 'real-projects/caravan', approval_id: 'PENDING' }
    ],
    deny_globs: ['**/.env', '**/*.pem', '**/*.key', '**/id_rsa*'],
    redaction: { enabled: true, strip_source_snippets: true },
    audit_log: 'outputs/audit/source-upload.jsonl'
  }),
  'utf8'
);

try {
  const compliance = loadCompliance(configPath);

  let gate = checkSource({ root, source: path.join(tiny, 'src'), compliance });
  assert.strictEqual(gate.allowed, true);
  assert.strictEqual(gate.libraryId, 'tinyxml2');
  assert.strictEqual(gate.sourceRoot, 'real-projects/tinyxml2');

  gate = checkSource({ root, source: path.join(caravan, 'src'), compliance });
  assert.strictEqual(gate.allowed, false);
  assert.strictEqual(gate.reason, 'source_root_not_approved');

  gate = checkSource({ root, source: path.join(tiny, '.env'), compliance });
  assert.strictEqual(gate.allowed, false);
  assert.strictEqual(gate.reason, 'source_path_denied');

  gate = checkSource({ root, source: path.join(temp, 'outside'), compliance });
  assert.strictEqual(gate.allowed, false);
  assert.strictEqual(gate.reason, 'source_outside_workspace');

  gate = checkSource({ root, source: demo, compliance });
  assert.strictEqual(gate.allowed, true);
  assert.strictEqual(gate.libraryId, 'synthetic');

  gate = checkSource({ root, source: tiny, compliance: null });
  assert.strictEqual(gate.reason, 'compliance_missing');

  assert.strictEqual(checkLibrary(compliance, 'tinyxml2').reason, 'library_approval_pending');
  assert.strictEqual(checkLibrary(compliance, 'missing').reason, 'library_not_approved');
  assert.strictEqual(
    checkLibrary({ approved_libraries: [{ id: 'x', approval_id: 'APPROVED-1' }] }, 'x').allowed,
    true
  );

  const record = appendAudit({
    root,
    compliance,
    event: 'upload_denied',
    fields: {
      library_id: 'tinyxml2',
      source_root: 'real-projects/tinyxml2',
      chunk_count: 2,
      provider: 'unit-test',
      approval_id: 'PENDING',
      result: 'denied',
      reason: 'source_path_denied',
      source_code: 'SECRET=do-not-log',
      api_key: 'should-be-dropped'
    }
  });
  assert.deepStrictEqual(Object.keys(record), AUDIT_FIELDS);
  assert.strictEqual(record.source_code, undefined);
  assert.strictEqual(record.api_key, undefined);
  assert.ok(!JSON.stringify(record).includes('SECRET'));

  const absolute = appendAudit({
    root,
    compliance,
    event: 'upload_allowed',
    fields: {
      library_id: 'tinyxml2',
      source_root: 'C:\\secret\\tinyxml2',
      chunk_count: 0,
      provider: 'unit-test',
      approval_id: 'PENDING',
      result: 'allowed',
      reason: 'entry_gate'
    }
  });
  assert.strictEqual(absolute.source_root, '');

  const auditPath = path.join(root, 'outputs', 'audit', 'source-upload.jsonl');
  const lines = fs.readFileSync(auditPath, 'utf8').trim().split('\n');
  assert.strictEqual(lines.length, 2);
  assert.ok(!fs.readFileSync(auditPath, 'utf8').includes('C:\\secret'));
  console.log('compliance JS tests OK');
} finally {
  fs.rmSync(temp, { recursive: true, force: true });
}
