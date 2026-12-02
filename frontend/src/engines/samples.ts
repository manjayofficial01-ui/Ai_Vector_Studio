import { rasterize } from './export';

const SAMPLES: Array<{ name: string; svg: string }> = [
  {
    name: 'sample-logo.svg',
    svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
      <rect width="512" height="512" fill="#0f2027"/>
      <circle cx="256" cy="224" r="132" fill="#34d6b3"/>
      <path d="M170 300 256 112 342 300Z" fill="#f4f7f6"/>
      <rect x="120" y="366" width="272" height="12" rx="6" fill="#34d6b3"/>
      <text x="256" y="420" font-family="sans-serif" font-size="38" font-weight="700" fill="#eef4f2" text-anchor="middle">VECTOR</text>
    </svg>`,
  },
  {
    name: 'sample-chart.svg',
    svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
      <rect width="512" height="512" fill="#ffffff"/>
      <line x1="70" y1="70" x2="70" y2="440" stroke="#263238" stroke-width="4"/>
      <line x1="70" y1="440" x2="460" y2="440" stroke="#263238" stroke-width="4"/>
      <rect x="110" y="300" width="60" height="140" fill="#1565c0"/>
      <rect x="200" y="220" width="60" height="220" fill="#26a69a"/>
      <rect x="290" y="150" width="60" height="290" fill="#ef6b73"/>
      <rect x="380" y="260" width="60" height="180" fill="#f0b55b"/>
      <text x="256" y="60" font-family="sans-serif" font-size="28" font-weight="600" fill="#263238" text-anchor="middle">Quarterly revenue</text>
    </svg>`,
  },
  {
    name: 'sample-landscape.svg',
    svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
      <defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b3b6f"/><stop offset="1" stop-color="#e98b6d"/></linearGradient></defs>
      <rect width="512" height="512" fill="url(#sky)"/>
      <circle cx="370" cy="150" r="52" fill="#ffd9a0"/>
      <path d="M0 350 150 220 300 350 420 260 512 350V512H0Z" fill="#244b4c"/>
      <path d="M0 420 170 320 330 430 512 330V512H0Z" fill="#132f33"/>
    </svg>`,
  },
];

export async function makeSampleFile(index: number): Promise<File> {
  const sample = SAMPLES[index % SAMPLES.length];
  const canvas = await rasterize(sample.svg, 512, 512);
  const blob = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((value) => (value ? resolve(value) : reject(new Error('Sample generation failed'))), 'image/png');
  });
  return new File([blob], sample.name, { type: 'image/png' });
}

export const SAMPLE_COUNT = SAMPLES.length;
