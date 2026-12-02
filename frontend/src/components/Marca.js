import React, { useMemo } from 'react';

// Identidad del fondo: la misma del tarjetón 2027 (azul marino + dorado, sello "JE").
export const AZUL = '#13294B';
export const DORADO = '#C9A54A';
export const CREMA = '#F1EFE8';

const f = (n) => n.toFixed(2);

// Anillo tipo guilloche (líneas finas que se entrecruzan, como en un billete)
const anillo = (R, A, n, curvas) => {
  const paths = [];
  for (let k = 0; k < curvas; k++) {
    const ph = (k / curvas) * ((2 * Math.PI) / n);
    let d = '';
    for (let i = 0; i <= 360; i++) {
      const t = (i / 360) * 2 * Math.PI;
      const r = R + A * Math.sin(n * (t + ph));
      d += `${i ? 'L' : 'M'}${f(r * Math.cos(t))} ${f(r * Math.sin(t))}`;
    }
    paths.push(`${d}Z`);
  }
  return paths;
};

export const Sello = ({ className = '', size = 120 }) => {
  const exterior = useMemo(() => anillo(50, 4.5, 24, 5), []);
  const interior = useMemo(() => anillo(38, 4, 16, 5), []);
  return (
    <svg className={className} width={size} height={size} viewBox="-60 -60 120 120" aria-hidden="true">
      {exterior.map((d, i) => <path key={`e${i}`} d={d} fill="none" stroke={DORADO} strokeWidth=".55" />)}
      <circle r="44.5" fill="none" stroke={DORADO} strokeWidth=".9" />
      {interior.map((d, i) => <path key={`i${i}`} d={d} fill="none" stroke={DORADO} strokeWidth=".5" />)}
      <circle r="32" fill={AZUL} stroke={DORADO} strokeWidth="1.1" />
      <circle r="29.6" fill="none" stroke={DORADO} strokeWidth=".55" />
      <text x="0" y="9" textAnchor="middle" fontFamily="Georgia, serif" fontStyle="italic" fontSize="27" fill={DORADO}>JE</text>
      <line x1="-14" y1="15" x2="14" y2="15" stroke={DORADO} strokeWidth=".7" />
    </svg>
  );
};

const Ondas = ({ className = '' }) => {
  const paths = useMemo(() => {
    const out = [];
    for (let k = 0; k < 7; k++) {
      let d = '';
      for (let x = 0; x <= 171; x += 1) {
        const y = 11 + 10 * Math.sin(x * 0.42 + k * 0.45) * Math.cos(x * 0.07 + k * 0.11);
        d += `${x ? 'L' : 'M'}${f(x)} ${f(y)}`;
      }
      out.push(d);
    }
    return out;
  }, []);
  return (
    <svg className={className} viewBox="0 0 171 22" preserveAspectRatio="none" aria-hidden="true">
      {paths.map((d, i) => <path key={i} d={d} fill="none" stroke={DORADO} strokeWidth=".3" opacity=".7" />)}
    </svg>
  );
};

// Panel grande del login: portada del tarjetón
export const PanelMarca = () => (
  <div className="relative w-full h-full flex items-center justify-center overflow-hidden" style={{ background: AZUL }}>
    <Ondas className="absolute left-0 top-8 w-full h-24" />
    <Ondas className="absolute left-0 bottom-8 w-full h-24" />
    <div
      className="relative flex flex-col items-center text-center px-12 py-16 mx-10"
      style={{ border: `2px solid ${DORADO}`, outline: `1px solid ${DORADO}`, outlineOffset: '-10px' }}
    >
      <Sello size={170} className="rounded-full" />
      <p className="mt-8 text-5xl italic" style={{ fontFamily: 'Georgia, serif', color: CREMA }}>Fondo de Ahorro</p>
      <p className="mt-3 text-2xl italic" style={{ fontFamily: 'Georgia, serif', color: DORADO }}>Johana Estrada</p>
      <div className="flex items-center gap-3 mt-6" aria-hidden="true">
        <span className="block w-20 h-px" style={{ background: DORADO }} />
        <span className="block w-2.5 h-2.5 rotate-45" style={{ background: DORADO }} />
        <span className="block w-20 h-px" style={{ background: DORADO }} />
      </div>
    </div>
  </div>
);

// Encabezado pequeño para las páginas internas
export const MarcaMini = () => (
  <div className="flex items-center gap-3">
    <Sello size={44} />
    <div className="leading-tight">
      <p className="text-lg italic text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>Fondo de Ahorro</p>
      <p className="text-sm italic text-[#9C7A2E]" style={{ fontFamily: 'Georgia, serif' }}>Johana Estrada</p>
    </div>
  </div>
);
