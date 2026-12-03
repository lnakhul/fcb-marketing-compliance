import { afterEach, expect, test, vi } from 'vitest';
import { ApiError, getHealth, workflowApi } from './client';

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

test('sends the demo identity and stale-write tokens, and exposes safe review failures', async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(
      JSON.stringify({
        code: 'review_failed',
        message: 'Review failed.',
        submission_id: 'submission-1',
      }),
      { status: 504, headers: { 'Content-Type': 'application/json' } },
    ),
  );
  vi.stubGlobal('fetch', fetchMock);
  const pending = workflowApi.retry('marketing', 'submission-1', {
    expected_version: 2,
    expected_revision: 5,
  });
  await expect(pending).rejects.toMatchObject({
    status: 504,
    code: 'review_failed',
    submissionId: 'submission-1',
  });
  await expect(pending).rejects.toBeInstanceOf(ApiError);
  expect(fetchMock).toHaveBeenCalledWith('/api/submissions/submission-1/reviews', {
    method: 'POST',
    headers: { 'X-Demo-User': 'marketing', 'Content-Type': 'application/json' },
    body: JSON.stringify({ expected_version: 2, expected_revision: 5 }),
  });
});

test('rejects malformed successful workflow responses', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{"submission":{}}')));
  await expect(workflowApi.detail('marketing', 'submission-1')).rejects.toThrow('invalid response');
});
