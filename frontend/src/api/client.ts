export interface HealthResponse {
  readonly status: 'ok';
}

export async function getHealth(): Promise<HealthResponse> {
  const response = await fetch('/api/health');
  if (!response.ok) {
    throw new Error(`Health request failed with status ${response.status}.`);
  }
  const body: unknown = await response.json();
  if (typeof body !== 'object' || body === null || !('status' in body) || body.status !== 'ok') {
    throw new Error('The server returned an invalid health response.');
  }
  return { status: body.status };
}
