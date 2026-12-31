import {defineTheme} from '@astryxdesign/core/theme';
import {neutralTheme} from '@astryxdesign/theme-neutral/built';

const face = '"Chivo Mono", ui-monospace, Consolas, monospace';

// Astryx neutral set as station signage: ink borders, square corners, one signage typeface.
// One accent, for the main button and what is active. The rest is one background, one ink, one softer ink and one line,
// each tinted slightly towards the accent.
export const signalsenseTheme = defineTheme({
  name: 'signalsense',
  extends: neutralTheme,
  tokens: {
    '--color-accent': ['#2054E0', '#6F94F5'],
    '--color-on-accent': ['#EEF1F8', '#0A0F1E'],
    '--color-text-accent': ['#2054E0', '#8FACF8'],
    '--color-background-body': ['#EEF1F8', '#0A0F1E'],
    '--color-background-card': ['#EEF1F8', '#0A0F1E'],
    '--color-text-primary': ['#0A0F1E', '#EEF1F8'],
    '--color-text-secondary': ['#4C5670', '#7C87A3'],
    '--color-border': ['#7C87A3', '#7C87A3'],
    '--color-border-control': ['#7C87A3', '#7C87A3'],
    '--color-info': ['#0A0F1E', '#EEF1F8'],
    '--color-success': ['#0A0F1E', '#EEF1F8'],
    '--color-warning': ['#0A0F1E', '#EEF1F8'],
    '--color-error': ['#0A0F1E', '#EEF1F8'],
    '--color-info-muted': ['#EEF1F8', '#0A0F1E'],
    '--color-success-muted': ['#EEF1F8', '#0A0F1E'],
    '--color-warning-muted': ['#EEF1F8', '#0A0F1E'],
    '--color-error-muted': ['#EEF1F8', '#0A0F1E'],
    '--font-family-body': face,
    '--font-family-heading': face,
    // Tables, scores and alerts: the sizes in components/panels/grid.css
    '--text-body-size': 'var(--type-label)',
    '--text-body-leading': 'var(--leading-body)',
    '--text-label-size': 'var(--type-label)',
    '--text-supporting-size': 'var(--type-label)',
    '--radius-element': '0px',
    '--radius-container': '0px',
    '--radius-inner': '0px',
    '--radius-full': '0px',
  },
  // Other phases stay quieter than the one that has green
  components: {'progress-bar-track': {base: {backgroundColor: 'transparent', boxShadow: 'inset 0 0 0 1px var(--color-border)'}}, 'progress-bar-fill': {'variant:neutral': {backgroundColor: 'var(--color-border)'}}},
});
