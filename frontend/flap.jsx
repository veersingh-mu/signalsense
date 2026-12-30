/*! Split-flap digits, adapted from Split Flap Text 1.0.0 by @dorianbaffier (Kokonut UI, MIT License)
 *  https://21st.dev/@kokonutd/components/kokonut-split-flap-text  https://github.com/kokonut-labs/kokonutui
 *  Changed here: a tile flips straight to its new digit, so no false figure is ever shown. */
import {useLayoutEffect, useRef, useState} from 'react';

const FLIP = 220;    // one flap falling, ms
const STAGGER = 30;  // tiles start a beat apart, left to right

const Half = ({char, side, ref}) => <span className={`flap-half ${side}`} ref={ref}><span>{char}</span></span>;

function Tile({target, delay}) {
  const [shown, setShown] = useState(target);
  const [flip, setFlip] = useState(null);
  const top = useRef(null), bottom = useRef(null);

  if (shown !== target) {
    setShown(target);
    setFlip(matchMedia('(prefers-reduced-motion: reduce)').matches ? null : {from: shown, to: target});
  }

  // The old top falls on its hinge, then the new bottom lands
  useLayoutEffect(() => {
    if (!flip) return;
    const fall = top.current.animate([{transform: 'rotateX(0deg)'}, {transform: 'rotateX(-90deg)'}],
      {duration: FLIP / 2, delay, easing: 'cubic-bezier(0.5, 0, 0.9, 0.6)', fill: 'both'});
    const land = bottom.current.animate([{transform: 'rotateX(90deg)'}, {transform: 'rotateX(0deg)'}],
      {duration: FLIP / 2, delay: delay + FLIP / 2, easing: 'cubic-bezier(0.2, 0.6, 0.3, 1)', fill: 'both'});
    land.onfinish = () => setFlip(null);
    return () => { land.onfinish = null; fall.cancel(); land.cancel(); };
  }, [flip]);

  return (
    <span className={/\d/.test(target) ? 'flap' : 'flap mark'}>
      <Half char={target} side="top" />
      <Half char={flip ? flip.from : target} side="bottom" />
      {flip && <><Half char={flip.from} side="top" ref={top} /><Half char={flip.to} side="bottom" ref={bottom} /></>}
    </span>
  );
}

// Tiles are keyed from the right, so 9.9 to 10.0 adds a tile in front
export const Flap = ({text}) => (
  <span className="flaps">
    <span className="flaps-text">{text}</span>
    <span aria-hidden="true">{[...text].map((c, i) => <Tile key={text.length - i} target={c} delay={i * STAGGER} />)}</span>
  </span>
);
