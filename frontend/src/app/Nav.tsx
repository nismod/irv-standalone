import Menu from '@mui/icons-material/Menu';
import {
  AppBar,
  Button,
  Divider,
  Drawer,
  IconButton,
  List,
  ListItem,
  Link as MuiLink,
  LinkProps,
  Toolbar,
  Tooltip,
  Typography,
  styled,
} from '@mui/material';
import { Box } from '@mui/system';
import { FC, forwardRef, useCallback, useState } from 'react';
import { NavLink as RouterNavLink, LinkProps as RouterLinkProps } from 'react-router-dom';

import { viewSectionsState } from 'app/config/views';
import { useIsMobile } from './use-is-mobile';
import { withProps } from '@nismod/irv-lib/react/with-props';
import {
  mapLatUrlState,
  mapLonUrlState,
  mapZoomUrlState,
} from '@nismod/irv-lib/state/map-view/map-url';
import { globalStyleVariables } from 'app/theme';
import { useAtomValue } from 'jotai';
import { mapViewConfig } from '@nismod/irv-lib/state/map-view/map-view-config';
import { useAuthSessionQuery, useLogoutMutation } from '@nismod/irv-lib/auth/use-auth-session';

const Link = styled(MuiLink)({
  color: 'inherit',
  textDecoration: 'none',
});

const DrawerLink = styled(Link)({
  height: '100%',
  width: '100%',
  padding: '0.5rem 1rem',
  '&.active': {
    backgroundColor: '#eeeeee',
  },
});

const ToolbarLink = styled(Link)({
  padding: '0 3px 1px 3px',
  margin: '0 9px -10px 9px',
  borderBottom: '6px solid transparent',
  '&:hover,&:focus': {
    borderBottomColor: '#ffffffbc',
  },
  '&:active,&.active': {
    borderBottomColor: '#ffffff',
  },
});

function useMapQueryParams() {
  const rawLat = useAtomValue(mapLatUrlState);
  const rawLon = useAtomValue(mapLonUrlState);
  const rawZoom = useAtomValue(mapZoomUrlState);
  const mapViewState = useAtomValue(mapViewConfig);
  const safeLat = Number.isFinite(rawLat) ? rawLat : mapViewState.initialViewState.latitude;
  const safeLon = Number.isFinite(rawLon) ? rawLon : mapViewState.initialViewState.longitude;
  const safeZoom = Number.isFinite(rawZoom) ? rawZoom : mapViewState.initialViewState.zoom;
  const lat = safeLat.toFixed(5);
  const lon = safeLon.toFixed(5);
  const zoom = safeZoom.toFixed(2);
  const url = new URL(window.location.href);
  url.searchParams.set('lat', lat);
  url.searchParams.set('lon', lon);
  url.searchParams.set('zoom', zoom);
  // ignore user settings for assetsStyle, marine, and terrestrial parameters.
  ['assetsStyle', 'marine', 'terrestrial'].forEach((param) => {
    if (url.searchParams.has(param)) {
      url.searchParams.delete(param);
    }
  });
  return url.searchParams;
}

const ToolbarLinkWithRef = (props, ref) => {
  const viewSections = useAtomValue(viewSectionsState);
  const mapParams = useMapQueryParams();
  const { to, ...rest } = props;
  const views = Object.keys(viewSections);
  if (views.length === 0) {
    return <ToolbarLink component={RouterNavLink} ref={ref} to={to} {...rest} />;
  }
  const mapPages = views.map((view) => `/${view}`);
  const pageLink = mapPages.includes(to) ? `${to}?${mapParams}` : to;
  return <ToolbarLink component={RouterNavLink} ref={ref} to={pageLink} {...rest} />;
};
const ToolbarNavLink = forwardRef<HTMLAnchorElement, LinkProps & RouterLinkProps>(
  ToolbarLinkWithRef,
);

const DrawerLinkWithRef = (props, ref) => {
  const viewSections = useAtomValue(viewSectionsState);
  const mapParams = useMapQueryParams();
  const { to, ...rest } = props;
  const views = Object.keys(viewSections);
  if (views.length === 0) {
    return <DrawerLink component={RouterNavLink} ref={ref} to={to} {...rest} />;
  }
  const mapPages = views.map((view) => `/${view}`);
  const pageLink = mapPages.includes(to) ? `${to}?${mapParams}` : to;
  return <DrawerLink component={RouterNavLink} ref={ref} to={pageLink} {...rest} />;
};
const DrawerNavLink = forwardRef<HTMLAnchorElement, LinkProps & RouterLinkProps>(DrawerLinkWithRef);

const GrowingDivider = styled(Divider)({
  flexGrow: 1,
});

const drawerWidth = globalStyleVariables.mobileDrawerWidth;
const MobileDrawer = styled(Drawer)({
  width: drawerWidth,
  flexShrink: 0,
  [`& .MuiDrawer-paper`]: { width: drawerWidth, boxSizing: 'border-box' },
});

const NavTooltip = withProps(Tooltip, {
  enterDelay: 500,
  disableInteractive: true,
});

const UserSessionControls: FC<{ onLogout?: () => void }> = ({ onLogout }) => {
  const { data } = useAuthSessionQuery();
  const logoutMutation = useLogoutMutation();

  if (!data?.authenticated || !data.user) {
    return null;
  }

  const displayName =
    [data.user.first_name, data.user.last_name].filter(Boolean).join(' ') || data.user.username;

  return (
    <Box alignItems="center" display="flex" gap={1}>
      <Typography variant="body2">{displayName}</Typography>
      <Button
        color="inherit"
        disabled={logoutMutation.isPending}
        onClick={() => {
          logoutMutation.mutate();
          onLogout?.();
        }}
        size="small"
        variant="outlined"
      >
        {logoutMutation.isPending ? 'Logging out...' : 'Log out'}
      </Button>
    </Box>
  );
};

interface NavContentProps {
  appName: string;
  navItems: NavItemConfig[];
}

const MobileNavContent: FC<NavContentProps> = ({ appName, navItems }) => {
  const [drawerOpen, setDrawerOpen] = useState(false);

  const closeDrawer = useCallback(() => {
    setDrawerOpen(false);
  }, []);

  return (
    <>
      <IconButton color="inherit" onClick={() => setDrawerOpen((open) => !open)} title="Menu">
        <Menu />
      </IconButton>

      <ToolbarNavLink to="/" onClick={closeDrawer}>
        {appName}
      </ToolbarNavLink>

      <GrowingDivider />

      <UserSessionControls onLogout={closeDrawer} />

      <MobileDrawer open={drawerOpen} onClose={closeDrawer}>
        <Toolbar /> {/* Prevents app bar from concealing content*/}
        <List>
          <ListItem disablePadding>
            <DrawerNavLink to="/" onClick={closeDrawer}>
              Home
            </DrawerNavLink>
          </ListItem>
          {navItems.map(({ to, title, tooltip }) => (
            <NavTooltip key={to} title={tooltip} placement="right">
              <ListItem disablePadding>
                <DrawerNavLink to={to} onClick={closeDrawer}>
                  {title}
                </DrawerNavLink>
              </ListItem>
            </NavTooltip>
          ))}
        </List>
      </MobileDrawer>
    </>
  );
};

const DesktopNavContent: FC<NavContentProps> = ({ appName, navItems }) => (
  <>
    <ToolbarNavLink to="/">{appName}</ToolbarNavLink>

    {navItems.map(({ to, title, tooltip }) => (
      <NavTooltip key={to} title={tooltip} placement="bottom">
        <ToolbarNavLink to={to}>{title}</ToolbarNavLink>
      </NavTooltip>
    ))}

    <GrowingDivider />
    <UserSessionControls />
  </>
);

const topStripeHeight = 6;

export interface NavItemConfig {
  to: string;
  title: string;
  tooltip?: string;
}

/**
 * Client-side navigation for both mobile and desktop viewports.
 * Stores a subset of map layer state in the map view URLs.
 */
export const Nav: FC<{ height: number; navItems: NavItemConfig[] }> = ({ height, navItems }) => {
  const isMobile = useIsMobile();
  const mapConfig = useAtomValue(mapViewConfig);
  const appName = mapConfig.app.name;

  return (
    <AppBar position="fixed" sx={{ color: 'white' }}>
      <Box height={topStripeHeight} width="100%" bgcolor="rgb(197,206,0)" />
      <Toolbar
        variant="dense"
        sx={{
          backgroundColor: 'rgb(0,126,133)',
          height: height - topStripeHeight,
        }}
      >
        {isMobile ? (
          <MobileNavContent appName={appName} navItems={navItems} />
        ) : (
          <DesktopNavContent appName={appName} navItems={navItems} />
        )}
      </Toolbar>
    </AppBar>
  );
};
