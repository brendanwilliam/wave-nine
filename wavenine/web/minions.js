/* Minion drawings and counts, shared by the dashboard and the overlay. */

/* Original icons, drawn in a 32 x 32 box (the cannon is 40 wide). */
const ICON = {
  caster: `<path class="f" d="M13.5 3C8.6 3 6 6.8 6 11.4c0 1.6.3 3 .9 4.3L3.6 28.5c3 1.3 16.800 1.300 19.800 0L20.100 15.700c.6-1.3.9-2.700.9-4.300C21 6.800 18.400 3 13.500 3z"/>
    <path class="k" d="M13.500 7.200c-2.600 0-4 1.900-4 4.300 0 2.500 1.700 4.500 4 4.500s4-2 4-4.500c0-2.400-1.400-4.300-4-4.300z"/>
    <circle class="f" cx="11.900" cy="11.600" r="1.100"/><circle class="f" cx="15.100" cy="11.600" r="1.100"/>
    <path class="kl" stroke-width="1.500" d="M13.500 18.500v9.500"/>
    <path class="l" stroke-width="2.200" d="M27 12v17"/><circle class="f" cx="27" cy="7.500" r="3.600"/><circle class="k" cx="27" cy="7.500" r="1.300"/>`,
  melee: `<path class="l" stroke-width="3" d="M26 19.500L29.500 5"/><path class="l" stroke-width="2.200" d="M22.800 18.600l6.400 1.600"/>
    <path class="f" d="M10.500 17h11l2.500 11.500H9z"/>
    <path class="f" d="M16 3c-4.500 0-7.300 3-7.300 7.200V16h14.600v-5.800C23.300 6 20.500 3 16 3z"/>
    <path class="k" d="M11.300 9.800h9.400v2.500h-3.300V16h-2.800v-3.700h-3.300z"/>
    <circle class="k" cx="9.500" cy="21.500" r="7.200"/><circle class="f" cx="9.500" cy="21.500" r="6"/><circle class="kl" stroke-width="1.400" cx="9.500" cy="21.500" r="3.200"/>`,
  cannon: `<path class="f" d="M17 19l19 7.500V29H13z"/><path class="f" d="M7.500 9.500L27 3.800l3.400 9.600L12 20.500c-3.300 1-6.300-.4-7.300-3.600-.9-3.200.1-6.300 2.800-7.400z"/>
    <path class="f" d="M27.500 2l3.200-1 5 13.600-3.200 1.200z"/><path class="kl" stroke-width="1.400" d="M13.500 8l3.300 10"/>
    <circle class="k" cx="15" cy="22.500" r="8.200"/><circle class="l" stroke-width="2.400" cx="15" cy="22.500" r="6"/>
    <path class="l" stroke-width="1.500" d="M15 16.500v12M9 22.500h12"/><circle class="f" cx="15" cy="22.500" r="2"/>`,
};
let art = {};
function mark(kind, state, x, y, scale = 1) {
  const pic = art[kind], w = kind === 'cannon' && !pic ? 40 : 32, m = w / 2;
  const over = state === 'miss' ? `<path class="x" d="M${m - 12} 28L${m + 12} 4"/>`
    : state === 'likely' ? `<rect class="q" x="1" y="1" width="${w - 2}" height="30" rx="5"/>` : '';
  return `<g class="m ${state}" transform="translate(${x} ${y}) scale(${scale})">${pic ? `<image href="/art/${kind}?v=${pic}" width="${w}" height="32"/>` : ICON[kind]}${over}</g>`;
}

const gold = v => String(Math.round(v * 10) / 10);
const loss = v => v ? `-${gold(v)}g` : '0g';
const sum = o => o.melee + o.caster + o.cannon;
const stateOf = (w, kind, n) => n < w.got[kind] ? 'got' : w.settled || n < w.got[kind] + (w.missed || {})[kind] ? 'miss' : n < w.got[kind] + (w.missed || {})[kind] + (w.likely || {})[kind] ? 'likely' : '';
const gone = (w, kind) => w.settled ? w.of[kind] - w.got[kind] : (w.missed || {})[kind] + (w.likely || {})[kind] || 0;
const describe = w => `Wave ${w.wave}: ` + ['melee', 'caster', 'cannon'].filter(k => w.of[k]).map(k => `${w.got[k]} of ${w.of[k]} ${k}`).join(', ') + ' caught';
const each = (w, kind, place) => Array.from({ length: w.of[kind] }, (_, n) => mark(kind, stateOf(w, kind, n), ...place(n))).join('');

/* Fixed columns, so types line up down the page and cannon waves stand out at the end. */
const line = w => `<svg viewBox="0 0 278 32" preserveAspectRatio="xMinYMid meet" role="img" aria-label="${describe(w)}">`
  + each(w, 'melee', n => [n * 35, 0]) + each(w, 'caster', n => [119 + n * 35, 0]) + each(w, 'cannon', () => [238, 0]) + '</svg>';

