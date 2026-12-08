import { defineConfig } from '@hey-api/openapi-ts';

export default defineConfig({
  input: 'http://localhost:8000/schema/',
  output: './src/api-client',
  parser: {
    patch: (schema) => {
      // Keep the schema host out of the generated client's URL hints.
      if ('openapi' in schema) schema.servers = [];
    },
  },
  plugins: [{ name: '@hey-api/client-fetch', baseUrl: '/api' }],
});
