import './panels.css';
import {createRoot} from 'react-dom/client';
import {Theme} from '@astryxdesign/core/theme';
import {Banner} from '@astryxdesign/core/Banner';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {Table, proportional} from '@astryxdesign/core/Table';
import {Text} from '@astryxdesign/core/Text';
import {VStack} from '@astryxdesign/core/VStack';
import {signalsenseTheme} from './signalsense.js';
import {Flap} from './flap.jsx';

const MODE = {adaptive: 'var(--color-accent)', emergency: 'var(--color-text-primary)', fallback: 'var(--color-text-primary)'};

// A line's colour square: the one mark used for a mode, a controller or a trigger
const Lamp = ({colour, children}) => <span className="lamp"><i aria-hidden="true" style={{background: colour}} />{children}</span>;

const Status = ({time, duration, progress, mode, mode_label, details}) => (
  <div className="status">
    <span className="clock">Simulation time <b><Flap text={String(time)} /></b> of {duration}</span>
    <strong>{progress}</strong>
    <Lamp colour={MODE[mode]}><strong>{mode_label}</strong></Lamp>
    {details.map(d => <span key={d}>{d}</span>)}
  </div>
);

const Metrics = ({items}) => (
  <table className="board">
    <thead><tr><th scope="col">Measure</th><th scope="col" className="fixed">Fixed</th><th scope="col">Adaptive</th></tr></thead>
    <tbody>
      {items.map(m => (
        <tr key={m.name}>
          <th scope="row">{m.name}<small>{m.change}</small></th>
          <td className="fixed">{m.baseline}</td>
          <td className="live"><Flap text={String(m.value)} />{m.unit && <span> {m.unit}</span>}</td>
        </tr>
      ))}
    </tbody>
  </table>
);

const Scores = ({reason, items, top}) => (
  <>
    <p className="reason">{reason}</p>
    <VStack gap={4}>
      {items.map(s => (
        <ProgressBar key={s.name} label={s.active ? `${s.name} (current)` : s.name} value={Math.min(s.score, top)} max={top}
          variant={s.active ? 'accent' : 'neutral'} hasValueLabel formatValueLabel={() => s.score.toFixed(2)} />
      ))}
    </VStack>
  </>
);

const Steps = ({items}) => (
  <ol className="route">
    {items.map(([name, text], i) => <li key={name}><b>{i + 1}</b><div><h3>{name}</h3><p>{text}</p></div></li>)}
  </ol>
);

const Data = ({columns, rows}) => (
  <Table idKey="_id" density="compact" hasHover data={rows.map((r, i) => ({...r, _id: i}))}
    columns={columns.map(({weight, ...c}) => ({...c, width: proportional(weight || (c.align === 'end' ? 0.75 : 1), {minWidth: weight ? 260 : c.lamp ? 150 : c.align === 'end' ? 100 : 120}), renderCell: r => (c.lamp
      ? <Lamp colour={r._lamp}><Text>{r[c.key]}</Text></Lamp>
      : <Text hasTabularNumbers={c.align === 'end'}>{r[c.key]}</Text>)}))} />
);

const Message = ({status, title}) => <Banner status={status} title={title} />;

const VIEWS = {status: Status, metrics: Metrics, scores: Scores, steps: Steps, table: Data, message: Message};

// Streamlit component protocol
const post = (type, extra) => window.parent.postMessage({isStreamlitMessage: true, type, ...extra}, '*');
const host = document.getElementById('root');
const root = createRoot(host);
window.addEventListener('message', e => {
  if (e.data?.type !== 'streamlit:render') return;
  const {kind, ...props} = e.data.args;
  const View = VIEWS[kind];
  root.render(<Theme theme={signalsenseTheme} mode="light"><View {...props} /></Theme>);
});
let height = -1;
new ResizeObserver(() => {
  const next = Math.ceil(host.getBoundingClientRect().height);
  if (next !== height) { height = next; post('streamlit:setFrameHeight', {height}); }
}).observe(host);
post('streamlit:componentReady', {apiVersion: 1});
