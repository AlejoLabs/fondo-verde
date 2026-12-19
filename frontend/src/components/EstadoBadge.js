import React from 'react';
import { Snowflake, LogOut, Archive, CheckCircle2, UserMinus } from 'lucide-react';

// Estados que devuelve el backend (por ciclo):
// activo | congelado | entregado | retirado (retiró antes, sin intereses) | no_inscrito | archivado
export const ESTADOS = {
  entregado: {
    label: 'Entregado',
    className: 'bg-[#E4F2E8] text-[#2E6B45] border-[#2E6B45]/25',
    Icon: CheckCircle2,
  },
  retirado: {
    label: 'Retiró antes',
    className: 'bg-[#E4F2E8] text-[#2E6B45] border-[#2E6B45]/25',
    Icon: LogOut,
  },
  congelado: {
    label: 'Congelado',
    className: 'bg-[#E3F0F7] text-[#1F5F7A] border-[#1F5F7A]/20',
    Icon: Snowflake,
  },
  no_inscrito: {
    label: 'No está en este ciclo',
    className: 'bg-[#EEF0F3] text-[#5B6B84] border-[#5B6B84]/20',
    Icon: UserMinus,
  },
  archivado: {
    label: 'Archivado',
    className: 'bg-[#F1EFEA] text-[#6B6457] border-[#6B6457]/20',
    Icon: Archive,
  },
};

const EstadoBadge = ({ estado, className = '' }) => {
  const info = ESTADOS[estado];
  if (!info) return null;
  const { Icon } = info;
  return (
    <span
      data-testid={`estado-${estado}`}
      className={`inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-bold border ${info.className} ${className}`}
    >
      <Icon className="w-3.5 h-3.5" />
      {info.label}
    </span>
  );
};

export default EstadoBadge;
