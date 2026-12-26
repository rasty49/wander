import type { Category } from "@/lib/types";

/** Flat landscape per category. Drawn here, so no photo rights are needed. */
const LOOK: Record<Category, { sky: string; sun: string; far: string; mid: string; near: string; ink: string }> = {
  castle: { sky: "#f9c74f", sun: "#fff3c4", far: "#e88d3f", mid: "#a34a3a", near: "#4b2438", ink: "#2d1428" },
  old_town: { sky: "#9fd8e8", sun: "#fff6d8", far: "#5fb3bf", mid: "#2f7f86", near: "#134e55", ink: "#0c3339" },
  museum: { sky: "#ff9b85", sun: "#ffe1d6", far: "#e4604e", mid: "#a5304a", near: "#5a1b42", ink: "#34102b" },
  industry: { sky: "#ffb52e", sun: "#fff0c9", far: "#e8792b", mid: "#8d3b2e", near: "#33262f", ink: "#1b141a" },
  nature: { sky: "#cdeccf", sun: "#fffbe0", far: "#7fc29b", mid: "#2f8f6b", near: "#0b5d4b", ink: "#06392f" },
  lake: { sky: "#bfe3ff", sun: "#fff7d6", far: "#7db7e8", mid: "#2c7be5", near: "#123f8c", ink: "#0b2759" },
  culture: { sky: "#c9c3f5", sun: "#fff2d9", far: "#8f84dd", mid: "#5648ad", near: "#2c2468", ink: "#191443" },
  unusual: { sky: "#7be0c3", sun: "#fffbd1", far: "#37b99b", mid: "#e6438a", near: "#5b1a5e", ink: "#360d3a" },
};

/** Same id, same picture. The scene is wide, so narrow frames cut only empty land at the sides. */
function randoms(seed: string) {
  let state = 2166136261;
  for (const letter of seed) state = Math.imul(state ^ letter.charCodeAt(0), 16777619);
  return () => {
    state = Math.imul(state ^ (state >>> 15), 2246822507);
    state = Math.imul(state ^ (state >>> 13), 3266489909);
    return ((state ^= state >>> 16) >>> 0) / 4294967296;
  };
}

function hills(next: () => number, base: number, height: number) {
  const points = Array.from({ length: 13 }, (_, i) => [i * 80 - 280, base - next() * height] as const);
  let path = `M-280 240V${points[0]![1]}`;
  for (let i = 1; i < points.length; i++) {
    const [x0, y0] = points[i - 1]!;
    const [x1, y1] = points[i]!;
    path += `C${x0 + 40} ${y0} ${x1 - 40} ${y1} ${x1} ${y1}`;
  }
  return `${path}V240Z`;
}

export function Scene({ category, seed, className }: { category: Category; seed: string; className?: string }) {
  const look = LOOK[category];
  const next = randoms(seed);
  const sunX = 60 + next() * 280;
  const shift = Math.round(next() * 160) - 90;
  return (
    <svg className={className} viewBox="-220 34 840 206" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
      <rect x="-280" width="960" height="240" fill={look.sky} />
      <circle cx={sunX} cy={74 + next() * 30} r={24 + next() * 14} fill={look.sun} />
      <path d={hills(next, 165, 60)} fill={look.far} />
      <path d={hills(next, 190, 40)} fill={look.mid} />
      <g transform={`translate(${shift} 0)`} fill={look.ink}>{motif(category, look)}</g>
      <path d={hills(next, 222, 14)} fill={look.near} />
    </svg>
  );
}

function motif(category: Category, look: (typeof LOOK)[Category]) {
  switch (category) {
    case "castle":
      return (
        <>
          <path d="M130 215V128h8v-10h10v10h9v-10h10v10h9v-10h10v10h8v87zM250 215V108h7V96h10v12h10V96h10v12h10V96h10v12h7v107z" />
          <path d="M194 215v-58h9v-9h11v9h12v-9h11v9h13v58zM282 96V62l26 9-22 9v16z" />
          <path d="M214 215v-22a8 8 0 0 1 16 0v22zM154 150h8v16h-8zM276 132h9v18h-9z" fill={look.sun} />
        </>
      );
    case "old_town":
      return (
        <>
          <path d="M96 215v-66l30-34 30 34v66zM160 215v-82l27-38 27 38v82zM218 215v-60l32-32 32 32v60zM286 215v-74l25-32 25 32v74z" />
          <path d="M109 156h10v14h-10zM132 156h10v14h-10zM174 142h10v14h-10zM191 142h10v14h-10zM174 170h10v14h-10zM191 170h10v14h-10zM232 162h12v14h-12zM256 162h12v14h-12zM298 148h9v14h-9zM315 148h9v14h-9z" fill={look.sun} />
          <path d="M109 178l33 34M142 178l-33 34M232 182l36 32M268 182l-36 32" stroke={look.far} strokeWidth="4" />
        </>
      );
    case "museum":
      return (
        <>
          <path d="M96 215v-70l40-28v28l40-28v28l40-28v98zM222 215v-52h100v52z" />
          <path d="M108 160h22v26h-22zM148 160h22v26h-22zM188 160h20v26h-20z" fill={look.sky} />
          <circle cx="272" cy="142" r="20" fill={look.sun} />
          <path d="M240 178h64v8h-64z" fill={look.sky} />
        </>
      );
    case "industry":
      return (
        <>
          <path d="M178 215l28-128h10l-24 128zM252 215l-32-128h-10l28 128z" />
          <path d="M196 132h42v7h-42zM189 164h56v7h-56z" />
          <circle cx="198" cy="84" r="16" fill="none" stroke={look.ink} strokeWidth="6" />
          <circle cx="232" cy="84" r="16" fill="none" stroke={look.ink} strokeWidth="6" />
          <path d="M104 215V122h14v93zM126 215v-76h12v76zM270 215v-46h76v46z" />
          <path d="M284 180h10v14h-10zM304 180h10v14h-10zM324 180h10v14h-10z" fill={look.sun} />
        </>
      );
    case "nature":
      return (
        <>
          <path d="M150 215c-4-40 8-92 24-94 12-2 12 24 16 94zM196 215c2-54 12-80 24-78 14 2 16 40 18 78z" />
          {[96, 122, 262, 290, 322].map((x, i) => (
            <path key={x} d={`M${x} ${150 - (i % 3) * 12}l18 34h-9l14 30h-46l14-30h-9z`} fill={look.near} />
          ))}
        </>
      );
    case "lake":
      return (
        <>
          <path d="M-400 176h1200v64H-400z" fill={look.mid} />
          <path d="M196 96v70h-44zM204 82l50 84h-50zM140 172h124l-16 18h-92z" />
          <path d="M60 196h64M286 190h80M250 208h54M110 214h70" stroke={look.sky} strokeWidth="4" strokeLinecap="round" />
        </>
      );
    case "culture":
      return (
        <>
          <path d="M160 215v-84l14-62 14 62v84zM226 215v-84l14-62 14 62v84zM188 215v-60l19-20 19 20v60zM262 215v-44h54v44z" />
          <circle cx="207" cy="166" r="9" fill={look.sun} />
          <path d="M170 142h8v24h-8zM236 142h8v24h-8zM200 190h14v25h-14z" fill={look.sun} />
        </>
      );
    case "unusual":
      return (
        <>
          <path d="M90 206c40 0 46-60 78-60s22 48 54 48c40 0 58-108 18-108s-26 108 20 108c34 0 30-44 62-44" fill="none" stroke={look.mid} strokeWidth="9" strokeLinecap="round" />
          <path d="M126 186v30M168 150v66M214 194v22M258 192v24M300 172v44" stroke={look.ink} strokeWidth="5" />
        </>
      );
  }
}
