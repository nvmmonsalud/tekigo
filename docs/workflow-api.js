// API requests for the local import and document review pages.
async function workflowApi(url, options = {}) {
  const headers = new Headers(options.headers);
  if (options.method === 'POST') {
    // A form can stay open across server restarts. Acquire the token before uploading.
    const session = await workflowApi('/api/import-session');
    if (!session?.token) throw Error('取込セッションを取得できません / Import session unavailable.');
    headers.set('X-Import-Token', session.token);
  }
  const response = await fetch(url, {...options, headers, cache: 'no-store'});
  const fallback = 'サーバーの応答を確認してください / Unexpected response from the local server (HTTP '+response.status+').';
  if (!response.headers.get('Content-Type')?.includes('application/json')) throw Error(fallback);
  const data = await response.json().catch(() => { throw Error(fallback); });
  if (!response.ok) throw Error(data?.error || fallback);
  return data;
}
