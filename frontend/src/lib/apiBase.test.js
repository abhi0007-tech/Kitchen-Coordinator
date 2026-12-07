import assert from 'node:assert/strict';
import test from 'node:test';

import { apiUrl } from './apiBase.js';

test('API base preserves routes and same-origin session requests', () => {
  assert.equal(apiUrl('/health', '/api', 'https://kitchen.example'), '/api/health');
  assert.equal(apiUrl('/auth/me', '/api/', 'https://kitchen.example'), '/api/auth/me');
  assert.equal(apiUrl('/health', 'https://kitchen.example/api', 'https://kitchen.example'), '/api/health');
});

test('API configuration rejects cross-origin URLs and credential-bearing URLs without echoing values', () => {
  for (const base of ['https://other.example/api', 'https://dummy-secret@kitchen.example/api', '/api?key=dummy-secret', '/api#dummy-secret', 'javascript:dummy-secret']) {
    assert.throws(() => apiUrl('/health', base, 'https://kitchen.example'), (error) => !error.message.includes('dummy-secret') && error.message.includes('VITE_API_BASE_URL'));
  }
});
