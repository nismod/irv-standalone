import { atom } from 'jotai';

import { atomWithStoredStr } from '@nismod/irv-lib/state/map-view/map-url';
import { sectionStyleValueState } from '@nismod/irv-lib/state/sections';

import { RegionLevel } from '../metadata';

export const regionLevelState = atomWithStoredStr<RegionLevel>('regLevel', 'parish');

export const regionsStyleState = atom((get) => get(sectionStyleValueState('regions')));

export const showPopulationState = atom((get) => get(regionsStyleState) === 'population');
