import { StoryObj, Meta } from '@storybook/react-vite';
import { scenarioDimensions } from '@nismod/irv-lib/model-scenarios/scenarios';
import { dataParamState } from '@nismod/irv-lib/state/data-params';
import { createStore, Provider } from 'jotai';
import { expect, fn, waitFor } from 'storybook/test';

import { AdaptationsSidebar } from './AdaptationsSidebar';
import { RankedAdaptationAssets } from './FeatureAdaptationsTable';
import { adaptationScenarioState } from 'data-layers/networks/state/layer';
import { http, HttpResponse } from 'msw';
import mockItemSearch from 'mocks/details/adaptations/mockItemSearch.json';
import mockItem from 'mocks/details/adaptations/mockItem.json';

const sortedAdaptationsPath = '/api/map/features/sorted-by/adaptation';
const sortedAdaptationsRequest = fn();
const assetScope = { sector: 'power', subsector: 'transmission', asset_type: 'pole' };
const scenario = {
  hazard: 'TC',
  parameters: { rcp: '4.5' },
  adaptation_name: 'Upgrade wooden poles to steel',
  adaptation_protection_level: 0.76,
};

const meta = {
  title: 'Details/AdaptationsSidebar',
  component: AdaptationsSidebar,
  parameters: {
    msw: {
      handlers: [
        http.get('/api/map/config', () =>
          HttpResponse.json({
            count: 1,
            next: null,
            previous: null,
            results: [{ config_name: 'currency', config_value: 'JMD', config_type: 'string' }],
          }),
        ),
        http.get('/api/map/raster-layers', () =>
          HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
        ),
        http.get('/api/map/model-scenarios/adaptation', () => HttpResponse.json([scenario])),
        http.get(sortedAdaptationsPath, ({ request }) => {
          const url = new URL(request.url);
          if (
            Object.entries(assetScope).every(
              ([key, value]) => url.searchParams.get(key) === value,
            ) &&
            url.searchParams.get('field') === 'avoided_ead_mean' &&
            JSON.parse(url.searchParams.get('dimensions')).parameters.rcp === '4.5'
          ) {
            sortedAdaptationsRequest(url.pathname, document.baseURI);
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
} as Meta;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {
  loaders: [
    () => {
      // The sidebar normally receives its asset selection from the adaptation controls.
      const store = createStore();
      for (const [param, value] of Object.entries(assetScope)) {
        store.set(dataParamState({ group: 'adaptation', param }), value);
      }
      return { store };
    },
  ],
  render: (_, { loaded }) => (
    <Provider store={loaded.store}>
      <AdaptationsSidebar />
    </Provider>
  ),
  play: async ({ canvas, loaded }) => {
    await expect(canvas.getByRole('heading', { name: 'Adaptation Options' })).toBeVisible();
    const store: ReturnType<typeof createStore> = loaded.store;
    await waitFor(
      () => {
        const { catalog, result } = store.get(adaptationScenarioState);
        expect(result, catalog?.error ?? 'Adaptation scenario was not loaded').toEqual(scenario);
      },
      { timeout: 10000 },
    );
  },
};

export const RankedAssetsFromNestedPage: Story = {
  render: () => (
    <RankedAdaptationAssets
      layerSpec={assetScope}
      fieldSpec={{
        fieldGroup: 'adaptation',
        field: 'avoided_ead_mean',
        fieldDimensions: scenarioDimensions(scenario),
        fieldParams: {},
        unit: 'JMD',
      }}
    />
  ),
  play: async ({ mount }) => {
    sortedAdaptationsRequest.mockClear();
    const base = document.createElement('base');
    base.href = '/reports/assets';
    document.head.prepend(base);
    try {
      const canvas = await mount();
      await canvas.findAllByTitle('Zoom in to asset', {}, { timeout: 10000 });
      await expect(sortedAdaptationsRequest).toHaveBeenCalledWith(sortedAdaptationsPath, base.href);
    } finally {
      base.remove();
    }
  },
};
