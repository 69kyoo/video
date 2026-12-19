import React from 'react';
import {AbsoluteFill, Sequence, interpolate, useCurrentFrame, useVideoConfig, staticFile, Easing} from 'remotion';

const ACCENT = '#E3361F';
const WHITE = '#F4F4F2';
const fontFaces = `
@font-face{font-family:'InterD';src:url('${staticFile('fonts/InterDisplay-Light.otf')}');font-weight:300}
@font-face{font-family:'InterD';src:url('${staticFile('fonts/InterDisplay-Regular.otf')}');font-weight:400}
@font-face{font-family:'InterD';src:url('${staticFile('fonts/InterDisplay-Medium.otf')}');font-weight:500}
@font-face{font-family:'InterD';src:url('${staticFile('fonts/InterDisplay-SemiBold.otf')}');font-weight:600}
@font-face{font-family:'InterD';src:url('${staticFile('fonts/InterDisplay-Bold.otf')}');font-weight:700}`;

const ease = Easing.bezier(0.22, 1, 0.36, 1);
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

type Item = {type: string; text: string; sub: string; from: number; to: number; index: number};

// fade in/out envelope for an item of length `len`
const useEnvelope = (len: number, inF = 14, outF = 12) => {
  const f = useCurrentFrame();
  return Math.min(interpolate(f, [0, inF], [0, 1], clamp), interpolate(f, [len - outF, len], [1, 0], clamp));
};

const Reveal: React.FC<{delay?: number; children: React.ReactNode; dur?: number}> = ({delay = 0, children, dur = 18}) => {
  const f = useCurrentFrame();
  const p = interpolate(f - delay, [0, dur], [0, 1], {...clamp, easing: ease});
  return (
    <div style={{overflow: 'hidden', display: 'block'}}>
      <div style={{transform: `translateY(${(1 - p) * 110}%)`, opacity: p}}>{children}</div>
    </div>
  );
};

const Backdrop: React.FC<{kind: 'corner' | 'bottom' | 'full'; opacity: number}> = ({kind, opacity}) => {
  const bg = kind === 'corner'
    ? 'radial-gradient(ellipse 1150px 620px at 0% 100%, rgba(0,0,0,0.78) 0%, rgba(0,0,0,0.45) 45%, rgba(0,0,0,0) 100%)'
    : kind === 'bottom'
    ? 'linear-gradient(to top, rgba(0,0,0,0.8) 0%, rgba(0,0,0,0.5) 22%, rgba(0,0,0,0) 45%)'
    : 'radial-gradient(ellipse 1300px 520px at 50% 50%, rgba(0,0,0,0.72) 0%, rgba(0,0,0,0.5) 55%, rgba(0,0,0,0.25) 100%)';
  return <AbsoluteFill style={{background: bg, opacity}} />;
};

const Chapter: React.FC<{it: Item}> = ({it}) => {
  const f = useCurrentFrame();
  const len = it.to - it.from;
  const env = useEnvelope(len, 1, 14);
  const bar = interpolate(f, [0, 16], [0, 44], {...clamp, easing: ease});
  return (
    <AbsoluteFill>
    <Backdrop kind="corner" opacity={env} />
    <div style={{position: 'absolute', left: 130, bottom: 150, opacity: env}}>
      <div style={{width: bar, height: 3, background: ACCENT, marginBottom: 18}} />
      <Reveal delay={4}><div style={{fontSize: 19, fontWeight: 500, letterSpacing: '0.55em', color: 'rgba(244,244,242,0.72)'}}>{it.text}</div></Reveal>
      <Reveal delay={9}><div style={{fontSize: 50, fontWeight: 300, letterSpacing: '0.26em', color: WHITE, marginTop: 8}}>{it.sub}</div></Reveal>
    </div>
    </AbsoluteFill>
  );
};

const Callout: React.FC<{it: Item}> = ({it}) => {
  const f = useCurrentFrame();
  const len = it.to - it.from;
  const env = useEnvelope(len, 1, 14);
  const line = interpolate(f, [0, 22], [0, 260], {...clamp, easing: ease});
  const ticks = [0, 1, 2, 3, 4, 5, 6, 7, 8];
  return (
    <AbsoluteFill>
    <Backdrop kind="corner" opacity={env} />
    <div style={{position: 'absolute', left: 130, bottom: 140, opacity: env, textShadow: '0 2px 18px rgba(0,0,0,0.7)'}}>
      <div style={{display: 'flex', alignItems: 'center', gap: 18, marginBottom: 16}}>
        <div style={{fontSize: 16, fontWeight: 600, color: ACCENT, letterSpacing: '0.2em'}}>{String(it.index).padStart(2, '0')}</div>
        <div style={{position: 'relative', width: 260, height: 10}}>
          <div style={{position: 'absolute', top: 4, width: line, height: 1, background: 'rgba(244,244,242,0.7)'}} />
          {ticks.map((t) => (
            <div key={t} style={{position: 'absolute', left: t * 32, top: t % 4 === 0 ? 0 : 2, width: 1, height: t % 4 === 0 ? 9 : 5,
              background: 'rgba(244,244,242,0.6)', opacity: interpolate(f, [6 + t * 1.5, 10 + t * 1.5], [0, 1], clamp)}} />
          ))}
        </div>
      </div>
      <Reveal delay={6}><div style={{fontSize: 44, fontWeight: 600, letterSpacing: '0.16em', color: WHITE}}>{it.text}</div></Reveal>
      <Reveal delay={12}><div style={{fontSize: 19, fontWeight: 500, letterSpacing: '0.38em', color: 'rgba(244,244,242,0.82)', marginTop: 12}}>{it.sub}</div></Reveal>
    </div>
    </AbsoluteFill>
  );
};

const Strokes: React.FC<{it: Item}> = ({it}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const len = it.to - it.from;
  const env = useEnvelope(len, 12, 14);
  const words = it.text.split('·').map((w) => w.trim());
  const active = Math.floor((f / fps) * 2.2) % words.length;
  return (
    <AbsoluteFill style={{opacity: env}}>
    <Backdrop kind="bottom" opacity={1} />
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: 120}}>
      <div style={{display: 'flex', gap: 34, alignItems: 'center'}}>
        {words.map((w, i) => (
          <React.Fragment key={w}>
            {i > 0 && <div style={{width: 5, height: 5, borderRadius: 3, background: 'rgba(244,244,242,0.35)'}} />}
            <div style={{fontSize: 34, fontWeight: i === active ? 600 : 400, letterSpacing: '0.2em',
              color: i === active ? WHITE : 'rgba(244,244,242,0.45)', textShadow: i === active ? '0 0 24px rgba(227,54,31,0.55)' : 'none',
              borderBottom: `2px solid ${i === active ? ACCENT : 'transparent'}`, paddingBottom: 8}}>{w}</div>
          </React.Fragment>
        ))}
      </div>
      <div style={{fontSize: 18, fontWeight: 500, letterSpacing: '0.42em', color: 'rgba(244,244,242,0.78)', marginTop: 22}}>{it.sub}</div>
    </AbsoluteFill>
    </AbsoluteFill>
  );
};

const Title: React.FC<{it: Item}> = ({it}) => {
  const f = useCurrentFrame();
  const p = interpolate(f, [0, 40], [0, 1], {...clamp, easing: ease});
  const tracking = interpolate(p, [0, 1], [0.62, 0.2]);
  const blur = interpolate(p, [0, 1], [14, 0]);
  const lines = interpolate(f, [14, 46], [0, 1], {...clamp, easing: ease});
  const sub = interpolate(f, [26, 46], [0, 1], {...clamp, easing: ease});
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center'}}>
      <Backdrop kind="full" opacity={interpolate(f, [0, 30], [0, 1], clamp)} />
      <div style={{position: 'absolute', top: '50%', marginTop: -150, width: interpolate(lines, [0, 1], [0, 46]), height: 3, background: ACCENT}} />
      <div style={{fontSize: 86, fontWeight: 600, color: WHITE, letterSpacing: `${tracking}em`, filter: `blur(${blur}px)`, opacity: p,
        textShadow: '0 4px 40px rgba(0,0,0,0.65)', whiteSpace: 'nowrap', marginRight: `-${tracking}em`}}>{it.text}</div>
      <div style={{display: 'flex', alignItems: 'center', gap: 28, marginTop: 30, opacity: sub}}>
        <div style={{width: interpolate(lines, [0, 1], [0, 160]), height: 1, background: 'rgba(244,244,242,0.55)'}} />
        <div style={{fontSize: 26, fontWeight: 400, letterSpacing: '0.62em', color: 'rgba(244,244,242,0.95)', marginRight: '-0.62em', fontWeight: 600}}>{it.sub}</div>
        <div style={{width: interpolate(lines, [0, 1], [0, 160]), height: 1, background: 'rgba(244,244,242,0.55)'}} />
      </div>
    </AbsoluteFill>
  );
};

const MAP: Record<string, React.FC<{it: Item}>> = {chapter: Chapter, callout: Callout, strokes: Strokes, title: Title};

export const Overlays: React.FC<{timeline: {overlays: Item[]}}> = ({timeline}) => (
  <AbsoluteFill style={{fontFamily: 'InterD, Inter, sans-serif', backgroundColor: 'transparent'}}>
    <style>{fontFaces}</style>
    {timeline.overlays.map((it, i) => {
      const C = MAP[it.type] ?? Callout;
      return (
        <Sequence key={i} from={it.from} durationInFrames={it.to - it.from} layout="none">
          <C it={it} />
        </Sequence>
      );
    })}
  </AbsoluteFill>
);
