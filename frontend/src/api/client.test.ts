import { afterEach, expect, test, vi } from 'vitest';
import { getHealth } from './client';

afterEach(() => {
  vi.unstubAllGlobals();
});

test('reads the health endpoint through the configured API path', async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response('{"status":"ok"}', { status: 200 }));
  vi.stubGlobal('fetch', fetchMock);
  await expect(getHealth()).resolves.toEqual({ status: 'ok' });
  expect(fetchMock).toHaveBeenCalledWith('/api/health');
});

test('surfaces an HTTP failure', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 503 })));
  await expect(getHealth()).rejects.toThrow('status 503');
});

test('rejects malformed health responses', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{"status":"unknown"}')));
  await expect(getHealth()).rejects.toThrow('invalid health response');
});
