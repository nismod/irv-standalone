import { ErrorBoundary } from '@nismod/irv-lib/react/ErrorBoundary';
import { StyleSelection } from '@nismod/irv-lib/sidebar/StyleSelection';
import { SidebarPanelSection } from '@nismod/irv-lib/sidebar/ui/SidebarPanelSection';
import { SidebarPanel } from '@nismod/irv-lib/sidebar/SidebarPanel';

import { BuildingsControl } from './BuildingsControl';

/**
 * Sidebar controls for the `buildings` layer.
 * Select building types to display on the map.
 * All building types are selected by default.
 */
export const BuildingsSection = () => {
  return (
    <SidebarPanel id="buildings" title="Buildings">
      <ErrorBoundary message="There was a problem displaying this section.">
        <SidebarPanelSection>
          <BuildingsControl />
        </SidebarPanelSection>
        <SidebarPanelSection variant="style">
          <StyleSelection id="buildings" />
        </SidebarPanelSection>
      </ErrorBoundary>
    </SidebarPanel>
  );
};
