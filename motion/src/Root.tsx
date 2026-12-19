import React from 'react';
import {Composition} from 'remotion';
import {Overlays} from './Overlays';
import timeline from './timeline.json';

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Overlays"
    component={Overlays}
    durationInFrames={timeline.durationInFrames}
    fps={timeline.fps}
    width={timeline.width}
    height={timeline.height}
    defaultProps={{timeline}}
  />
);
