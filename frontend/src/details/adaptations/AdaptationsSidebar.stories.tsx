import { StoryObj, Meta } from '@storybook/react-vite';
import { expect, fn, waitFor } from 'storybook/test';

import { AdaptationsSidebar } from './AdaptationsSidebar';
import { http, HttpResponse } from 'msw';
import mockItemSearch from 'mocks/details/adaptations/mockItemSearch.json';
import mockItem from 'mocks/details/adaptations/mockItem.json';
import rasterSourceDomains from 'mocks/raster_source_domains.json';
import { type RasterTileSource } from '@nismod/irv-lib/api-client';

const sortedAdaptationsPath = '/api/map/features/sorted-by/adaptation';
const sortedAdaptationsRequest = fn();

const meta = {
  title: 'Details/AdaptationsSidebar',
  component: AdaptationsSidebar,
} as Meta;

const rasterSourceResponse: RasterTileSource = {
  id: 1,
  keys: ['type', 'rp', 'rcp', 'epoch', 'confidence'],
};

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {
  parameters: {
    msw: {
      handlers: [
        http.get('/api/map/model-scenarios/adaptation', () =>
          HttpResponse.json([
            {
              hazard: 'TC',
              parameters: { rcp: '4.5' },
              adaptation_name: 'Upgrade wooden poles to steel',
              adaptation_protection_level: 0.76,
            },
          ]),
        ),
        http.get(sortedAdaptationsPath, ({ request }) => {
          const url = new URL(request.url);
          if (
            url.searchParams.get('sector') === 'power' &&
            url.searchParams.get('field') === 'avoided_ead_mean' &&
            JSON.parse(url.searchParams.get('dimensions')).parameters.rcp === '4.5'
          ) {
            sortedAdaptationsRequest(url.pathname);
            return HttpResponse.json(mockItemSearch);
          }
          return new HttpResponse(null, { status: 404 });
        }),
        http.get(/\/api\/map\/features\/\d+/, () => {
          return HttpResponse.json(mockItem);
        }),
        http.get('/api/tiles/raster/sources/:datasetId/domains', () => {
          return HttpResponse.json(rasterSourceDomains);
        }),
        http.get('/api/tiles/raster/sources/:sourceId', () => {
          return HttpResponse.json(rasterSourceResponse);
        }),
      ],
    },
  },
  play: async ({ mount }) => {
    sortedAdaptationsRequest.mockClear();
    // Resolve relative URLs as the browser would on a nested page.
    const base = document.createElement('base');
    base.href = '/reports/assets';
    document.head.prepend(base);
    try {
      await mount();
      await waitFor(() =>
        expect(sortedAdaptationsRequest).toHaveBeenCalledWith(sortedAdaptationsPath),
      );
    } finally {
      base.remove();
    }
  },
};
