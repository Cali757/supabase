import React from 'react';

type VisionFeedProps = {
  lastScreenshot: string;
  isCapturing: boolean;
};

export const VisionFeed: React.FC<VisionFeedProps> = ({ lastScreenshot, isCapturing }) => {
  return (
    <div className="h-full w-full relative">
      <img
        src={lastScreenshot}
        alt="Vision snapshot"
        className="h-full w-full object-cover opacity-90"
      />
      {isCapturing && (
        <div className="absolute bottom-6 left-6 bg-emerald-500/20 text-emerald-200 px-3 py-1 rounded-full text-[10px] font-black uppercase tracking-widest border border-emerald-500/40">
          Capturing
        </div>
      )}
    </div>
  );
};
