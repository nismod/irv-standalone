import { describe, expect, it } from 'vitest';
import { client } from './api-client/client.gen';

describe('generated API client', () => {
  it('defaults to the same-origin API', () => {
    expect(client.buildUrl({ url: '/map/config' })).toBe('/api/map/config');
  });

  it('accepts a base URL override', () => {
    expect(client.buildUrl({ url: '/map/config', baseUrl: 'https://example.com/api' })).toBe(
      'https://example.com/api/map/config',
    );
  });
});
