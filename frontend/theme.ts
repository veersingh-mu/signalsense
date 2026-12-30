import {defineTheme} from '@astryxdesign/core/theme';
import {neutralTheme} from '@astryxdesign/theme-neutral/built';

const face = '"Chivo Mono", ui-monospace, Consolas, monospace';

// Astryx neutral set as station signage: ink borders, square corners, one signage typeface.
// Blue is for what is live or chosen. Amber is for figures on an ink board, never for text on paper.
export const signalsenseTheme = defineTheme({
  name: 'signalsense',
  extends: neutralTheme,
  tokens: {
    '--color-accent': ['#2054E0', '#6F94F5'],
    '--color-on-accent': ['#FBFDFF', '#0A0D13'],
    '--color-text-accent': ['#2054E0', '#8FACF8'],
    '--color-background-body': ['#EDF0F4', '#0A0D13'],
    '--color-background-card': ['#FBFDFF', '#14181F'],
    '--color-text-primary': ['#0A0D13', '#EDF0F4'],
    '--color-text-secondary': ['#525A66', '#A9B1BD'],
    '--color-border': ['#BFC5CE', '#333A45'],
    '--color-border-control': ['#0A0D13', '#A9B1BD'],
    '--color-info': ['#2054E0', '#6F94F5'],
    '--color-info-muted': ['#DFE7FB', '#1C2A42'],
    '--color-success-muted': ['#DDF0E2', '#1B3322'],
    '--color-warning-muted': ['#FCEBC2', '#3A2F14'],
    '--color-error-muted': ['#FBE1DE', '#3F1E1B'],
    '--font-family-body': face,
    '--font-family-heading': face,
    '--radius-element': '0px',
    '--radius-container': '0px',
    '--radius-inner': '0px',
    '--radius-full': '0px',
  },
  // Other phases stay quieter than the one that has green
  components: {'progress-bar-track': {base: {backgroundColor: '#DCE1E8'}}, 'progress-bar-fill': {'variant:neutral': {backgroundColor: '#7E8896'}}},
});
