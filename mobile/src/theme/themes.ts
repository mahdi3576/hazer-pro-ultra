export type ThemeId =
  | 'aurora' | 'graphite' | 'platinum'
  | 'midnight-luxury' | 'emerald-finance' | 'purple-nebula'
  | 'arctic-minimal' | 'sunset-fusion' | 'obsidian-red' | 'ocean-breeze';

export type HazerTheme = {
  id: ThemeId;
  name: string;
  background: string;
  surface: string;
  primary: string;
  accent: string;
  text: string;
  muted: string;
  border: string;
};

// Aurora, Graphite and Platinum are initial coordinated mobile palettes.
// Replace their values with the exact desktop tokens when those source tokens are confirmed.
export const themes: Record<ThemeId, HazerTheme> = {
  aurora: {
    id: 'aurora', name: 'Obsidian Aurora',
    background: '#080D18', surface: '#111C2E', primary: '#5865F2',
    accent: '#45D6C5', text: '#F4F7FF', muted: '#9AA8BD', border: '#26354B'
  },
  graphite: {
    id: 'graphite', name: 'Titanium Graphite',
    background: '#111315', surface: '#1C2024', primary: '#7C8A99',
    accent: '#C4D0DC', text: '#F3F5F7', muted: '#A0A8B0', border: '#343B42'
  },
  platinum: {
    id: 'platinum', name: 'Arctic Platinum',
    background: '#F5F7FA', surface: '#FFFFFF', primary: '#64748B',
    accent: '#0EA5E9', text: '#172033', muted: '#64748B', border: '#DCE3EB'
  },
  'midnight-luxury': {
    id: 'midnight-luxury', name: 'Midnight Luxury',
    background: '#0B1120', surface: '#172554', primary: '#2563EB',
    accent: '#38BDF8', text: '#F8FAFC', muted: '#A7B4CA', border: '#263B68'
  },
  'emerald-finance': {
    id: 'emerald-finance', name: 'Emerald Finance',
    background: '#071F1A', surface: '#123C32', primary: '#087F5B',
    accent: '#20C997', text: '#E9FFF5', muted: '#9AC9B8', border: '#245B4D'
  },
  'purple-nebula': {
    id: 'purple-nebula', name: 'Purple Nebula',
    background: '#130C25', surface: '#251447', primary: '#6D28D9',
    accent: '#A78BFA', text: '#F5F0FF', muted: '#B8A9D7', border: '#3C2866'
  },
  'arctic-minimal': {
    id: 'arctic-minimal', name: 'Arctic Minimal',
    background: '#F8FAFC', surface: '#E2E8F0', primary: '#64748B',
    accent: '#0EA5E9', text: '#0F172A', muted: '#64748B', border: '#CBD5E1'
  },
  'sunset-fusion': {
    id: 'sunset-fusion', name: 'Sunset Fusion',
    background: '#1C1026', surface: '#48205E', primary: '#9B4DCA',
    accent: '#F08A5D', text: '#FFF7F0', muted: '#D7B6DC', border: '#633878'
  },
  'obsidian-red': {
    id: 'obsidian-red', name: 'Obsidian Red',
    background: '#09090B', surface: '#18181B', primary: '#DC2626',
    accent: '#F87171', text: '#FEE2E2', muted: '#B9A1A1', border: '#3F3F46'
  },
  'ocean-breeze': {
    id: 'ocean-breeze', name: 'Ocean Breeze',
    background: '#082F49', surface: '#075985', primary: '#0284C7',
    accent: '#67E8F9', text: '#ECFEFF', muted: '#A5D9E7', border: '#0E7490'
  }
};

export const defaultTheme: ThemeId = 'aurora';