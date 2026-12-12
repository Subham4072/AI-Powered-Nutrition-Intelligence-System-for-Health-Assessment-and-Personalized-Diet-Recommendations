import React from 'react';
import { NavLink } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  LayoutDashboard,
  UserCheck,
  UtensilsCrossed,
  ClipboardList,
  FileHeart,
  Activity,
  Sparkles,
  CalendarDays,
  LineChart,
  X,
} from 'lucide-react';
import VitanexLogo from './VitanexLogo';

export const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/health-profile', label: 'Health Profile', icon: UserCheck },
  { to: '/food-diary', label: 'Food Diary', icon: UtensilsCrossed },
  { to: '/symptom-assessment', label: 'Symptom Assessment', icon: ClipboardList },
  { to: '/blood-reports', label: 'Blood Reports', icon: FileHeart },
  { to: '/deficiency-analysis', label: 'Deficiency Analysis', icon: Activity },
  { to: '/recommendations', label: 'Recommendations', icon: Sparkles },
  { to: '/diet-plan', label: 'Diet Plan', icon: CalendarDays },
  { to: '/dashboard#progress', label: 'Progress', icon: LineChart },
];

export default function Sidebar({ isOpen, onClose }) {
  return (
    <>
      {/* Mobile Backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/45 backdrop-blur-sm lg:hidden transition-opacity"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      {/* Dark Forest-Green Sidebar */}
      <aside
        className={`fixed top-0 left-0 z-50 lg:z-40 w-72 h-screen max-h-screen bg-[#0F3D20] text-white border-r border-[#176B38]/30 flex flex-col transition-transform duration-300 ease-out overflow-hidden shadow-2xl ${
          isOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        {/* Subtle Decorative Botanical Corner Elements inside Sidebar */}
        <div className="absolute top-0 right-0 w-32 h-32 opacity-10 pointer-events-none text-[#DDF5D9]">
          <svg viewBox="0 0 100 100" fill="currentColor">
            <path d="M100 0 C60 0 0 60 0 100 C40 100 100 40 100 0 Z" />
            <path d="M100 0 Q50 50 0 100" stroke="#0F3D20" strokeWidth="2" fill="none" />
          </svg>
        </div>
        <div className="absolute bottom-28 -left-6 w-28 h-28 opacity-10 pointer-events-none text-[#DDF5D9]">
          <svg viewBox="0 0 100 100" fill="currentColor">
            <ellipse cx="50" cy="50" rx="40" ry="20" transform="rotate(-45 50 50)" />
          </svg>
        </div>

        {/* Brand Header */}
        <div className="flex items-center justify-between gap-3 px-5 py-5 sm:px-6 sm:py-6 border-b border-[#176B38]/30 relative z-10 shrink-0">
          <VitanexLogo
            size="h-12 w-12"
            withText={true}
            showSubtitle={true}
            variant="badge"
            className="transition-transform duration-200 hover:scale-105"
          />

          <button
            type="button"
            onClick={onClose}
            className="rounded-xl p-2 text-white/70 hover:bg-white/10 hover:text-white lg:hidden transition-colors"
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Navigation Links */}
        <nav
          className="flex-1 overflow-y-auto overscroll-contain px-4 py-5 space-y-1.5 relative z-10"
          aria-label="Main Navigation"
        >
          <p className="px-3 pb-2 text-[11px] font-bold uppercase tracking-wider text-[#DDF5D9]/60">
            Navigation Menu
          </p>

          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => {
            const isHashLink = to.includes('#');

            return (
              <NavLink
                key={to}
                to={to}
                end={end && !isHashLink}
                onClick={onClose}
                className={({ isActive }) => {
                  const active = !isHashLink && isActive;
                  return `group relative flex items-center gap-3.5 rounded-2xl px-4 py-3 text-sm font-medium transition-all duration-200 ${
                    active
                      ? 'bg-[#DDF5D9] text-[#176B38] font-bold shadow-md shadow-black/10'
                      : 'text-white/80 hover:bg-white/10 hover:text-white'
                  }`;
                }}
              >
                {({ isActive }) => {
                  const active = !isHashLink && isActive;
                  return (
                    <>
                      <Icon
                        className={`h-5 w-5 shrink-0 transition-transform duration-200 group-hover:scale-110 ${
                          active ? 'text-[#176B38]' : 'text-[#DDF5D9]/75 group-hover:text-white'
                        }`}
                      />
                      <span className="truncate">{label}</span>
                      {active && (
                        <span className="ml-auto flex h-2 w-2 rounded-full bg-[#176B38]" />
                      )}
                    </>
                  );
                }}
              </NavLink>
            );
          })}
        </nav>
      </aside>
    </>
  );
}
