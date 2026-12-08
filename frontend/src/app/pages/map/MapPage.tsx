import { FC } from 'react';

import { ErrorBoundary } from '@nismod/irv-lib/react/ErrorBoundary';
import { StateEffectRoot } from '@nismod/irv-lib/recoil/state-effects/StateEffectRoot';
import { useSyncRecoilState } from '@nismod/irv-lib/recoil/sync-state';

import { viewState, viewStateEffect, viewStateEffectState } from 'app/state/view';

import { MapPageDesktopLayout } from './layouts/MapPageDesktopLayout';
import { useIsMobile } from 'app/use-is-mobile';
import { MapPageMobileLayout } from './layouts/mobile/MapPageMobileLayout';
import { useParams } from 'react-router-dom';

export const MapPage: FC = () => {
  const { view } = useParams();
  useSyncRecoilState(viewState, view);

  const isMobile = useIsMobile();

  return (
    <ErrorBoundary message="There was a problem displaying this page.">
      <StateEffectRoot state={viewStateEffectState} effect={viewStateEffect} />
      {isMobile ? <MapPageMobileLayout /> : <MapPageDesktopLayout />}
    </ErrorBoundary>
  );
};
