'use strict';

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const AUDIT_FIELDS = [
  'ts',
  'event',
  'library_id',
  'source_root',
  'chunk_count',
  'config_sha256',
  'provider',
  'approval_id',
  'result',
  'reason'
];

const ABSOLUTE = /^(?:[A-Za-z]:[\\/]|\/)/;
const CODE = /^[A-Za-z0-9_.:-]{1,200}$/;

function normalizeRoot(value) {
  return String(value || '').replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
}

function loadCompliance(configPath) {
  if (!fs.existsSync(configPath)) return null;
  const data = JSON.parse(fs.readFileSync(configPath, 'utf8'));
  if (Number(data.schema_version) !== 1) {
    throw new Error(`unsupported compliance schema_version: ${data.schema_version}`);
  }
  return { ...data, configPath };
}

function sha256File(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

function globToRegExp(glob) {
  const escaped = String(glob).replace(/([.+^${}()|[\]\\])/g, '\\$1');
  const pattern = escaped
    .replace(/\*\*\//g, '(?:.*/)?')
    .replace(/\*\*/g, '.*')
    .replace(/\*/g, '[^/]*')
    .replace(/\?/g, '[^/]');
  return new RegExp('^' + pattern + '$');
}

function matchesDeny(relative, globs) {
  const name = relative.split('/').pop();
  return (globs || []).some(glob => {
    const pattern = globToRegExp(glob);
    const stripped = String(glob).replace(/\*\*\//g, '');
    const short = globToRegExp(stripped);
    return pattern.test(relative) || short.test(relative) || short.test(name);
  });
}

function realPath(value) {
  try {
    return fs.realpathSync(value);
  } catch {
    return path.resolve(value);
  }
}

function checkSource({ root, source, compliance }) {
  if (!compliance) {
    return {
      allowed: false,
      reason: 'compliance_missing',
      relative: '',
      sourceRoot: '',
      libraryId: '',
      approvalId: ''
    };
  }
  const relative = path.relative(realPath(root), realPath(source)).split(path.sep).join('/');
  if (!relative || relative === '.' || relative === '..' || relative.startsWith('../')) {
    return {
      allowed: false,
      reason: 'source_outside_workspace',
      relative: '',
      sourceRoot: '',
      libraryId: '',
      approvalId: ''
    };
  }
  if (matchesDeny(relative, compliance.deny_globs || [])) {
    return {
      allowed: false,
      reason: 'source_path_denied',
      relative,
      sourceRoot: '',
      libraryId: '',
      approvalId: ''
    };
  }
  const roots = (compliance.allowed_source_roots || []).map(normalizeRoot);
  const sourceRoot = roots.find(item => relative === item || relative.startsWith(item + '/')) || '';
  if (!sourceRoot) {
    return {
      allowed: false,
      reason: 'source_root_not_approved',
      relative,
      sourceRoot: '',
      libraryId: '',
      approvalId: ''
    };
  }
  const library = (compliance.approved_libraries || []).find(item => {
    const policyPath = normalizeRoot(item.path);
    return relative === policyPath || relative.startsWith(policyPath + '/');
  });
  return {
    allowed: true,
    reason: 'ok',
    relative,
    sourceRoot,
    libraryId: library ? String(library.id || '') : 'synthetic',
    approvalId: library ? String(library.approval_id || '') : ''
  };
}

function checkLibrary(compliance, libraryId) {
  const library = (compliance.approved_libraries || []).find(
    item => String(item.id) === String(libraryId)
  );
  if (!library) return { allowed: false, reason: 'library_not_approved' };
  const approval = String(library.approval_id || '');
  if (!approval || approval.toUpperCase() === 'PENDING') {
    return { allowed: false, reason: 'library_approval_pending' };
  }
  return { allowed: true, reason: 'ok' };
}

function safeText(value) {
  if (value === null || value === undefined) return '';
  const text = String(value);
  if (ABSOLUTE.test(text)) return '';
  return text.slice(0, 200);
}

function safeCode(value) {
  const text = value === null || value === undefined ? '' : String(value);
  return CODE.test(text) ? text : 'invalid_reason';
}

function appendAudit({ root, compliance, event, fields = {} }) {
  if (!compliance || !compliance.audit_log) throw new Error('compliance audit_log missing');
  const record = {};
  for (const key of AUDIT_FIELDS) record[key] = '';
  record.ts = safeText(fields.ts || new Date().toISOString());
  record.event = safeCode(event);
  if (record.event === 'invalid_reason') throw new Error('invalid audit event');
  for (const key of ['library_id', 'source_root', 'config_sha256', 'provider', 'approval_id', 'result']) {
    record[key] = safeText(fields[key]);
  }
  if (!record.config_sha256 && compliance.configPath) {
    record.config_sha256 = sha256File(compliance.configPath);
  }
  const chunkCount = Number(fields.chunk_count);
  record.chunk_count = Number.isFinite(chunkCount) ? chunkCount : 0;
  record.reason = safeCode(fields.reason);

  const target = path.resolve(root, compliance.audit_log);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.appendFileSync(target, JSON.stringify(record) + '\n', 'utf8');
  return record;
}

module.exports = {
  AUDIT_FIELDS,
  loadCompliance,
  checkSource,
  checkLibrary,
  appendAudit,
  sha256File,
  matchesDeny
};
