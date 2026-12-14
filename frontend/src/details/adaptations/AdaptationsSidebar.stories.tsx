import { StoryObj, Meta } from '@storybook/react-vite';
import { expect, fn } from 'storybook/test';

import { AdaptationsSidebar } from './AdaptationsSidebar';
import { http, HttpResponse } from 'msw';
import mockItemSearch from 'mocks/details/adaptations/mockItemSearch.json';
import mockItem from 'mocks/details/adaptations/mockItem.json';

const sortedAdaptationsPath = '/api/map/features/sorted-by/adaptation';
const sortedAdaptationsRequest = fn();

const meta = {
  title: 'Details/AdaptationsSidebar',
  component: AdaptationsSidebar,
} as Meta;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {
  parameters: {
    msw: {
      handlers: [
        http.get('/api/map/config', () =>
          HttpResponse.json({
            count: 1,
            next: null,
            previous: null,
            results: [{ config_name: 'currency', config_value: 'J$', config_type: 'string' }],
          }),
        ),
        http.get('/api/map/raster-layers', () =>
          HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
        ),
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
      const canvas = await mount();
      await canvas.findAllByTitle('Zoom in to asset', {}, { timeout: 10000 });
      await expect(sortedAdaptationsRequest).toHaveBeenCalledWith(sortedAdaptationsPath);
    } finally {
      base.remove();
    }
  },
};
