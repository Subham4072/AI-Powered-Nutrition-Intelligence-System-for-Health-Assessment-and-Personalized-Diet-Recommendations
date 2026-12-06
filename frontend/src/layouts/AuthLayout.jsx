import React from 'react';
import { Link } from 'react-router-dom';
import { Sparkles, Leaf } from 'lucide-react';
import VitanexLogo from '../components/VitanexLogo';
import monsteraImg from '../assets/monstera-pot-3d.png';

/**
 * AuthLayout
 * Centered floating healthcare SaaS authentication card layout.
 * - Desktop & Tablet: Centered 2-column floating container (max-width: 1100px, height: ~650px)
 * - Mobile: Single-column floating card with a compact botanical header above the form
 */
export default function AuthLayout({
  heading,
  subtitle,
  children,
}) {
  return (
    <div className="min-h-screen w-full bg-[#F8FAF7] text-[#1E293B] flex items-center justify-center px-4 py-6 sm:px-6 sm:py-8 overflow-x-hidden">
      {/* Centered Floating Authentication Container */}
      <div className="w-[94%] sm:w-[90%] max-w-[540px] md:max-w-[920px] lg:max-w-[1100px] md:h-[630px] lg:h-[650px] md:max-h-[calc(100vh-60px)] grid grid-cols-1 md:grid-cols-2 rounded-[24px] overflow-hidden bg-white border border-[#166534]/10 shadow-[0_20px_60px_rgba(22,101,52,0.10)]">
        {/* MOBILE COMPACT BOTANICAL BANNER (Hidden on Tablet/Desktop) */}
        <div className="md:hidden bg-gradient-to-r from-[#EFF9F2] via-[#E5F5EA] to-[#DCFCE7] px-5 py-4 flex items-center justify-between gap-3 border-b border-[#166534]/10">
          <div className="min-w-0">
            <span className="inline-flex items-center gap-1 rounded-full bg-white/80 px-2.5 py-0.5 text-[10px] font-semibold text-[#166534] border border-[#166534]/10 mb-1.5">
              <Sparkles className="h-2.5 w-2.5 text-[#10B981]" aria-hidden="true" />
              Daily Wellness
            </span>
            <p className="font-display text-sm font-bold text-[#166534] leading-snug">
              Small Steps, Healthier Life.
            </p>
            <p className="text-[11px] text-[#475569] mt-0.5 line-clamp-2">
              Balanced nutrition &amp; personalized insights.
            </p>
          </div>
          <img
            src={monsteraImg}
            alt="Monstera plant in minimal white ceramic pot"
            className="h-20 w-20 shrink-0 object-contain [mask-image:radial-gradient(closest-side,black_75%,transparent_100%)]"
          />
        </div>

        {/* LEFT SECTION — AUTHENTICATION FORM */}
        <div className="bg-white flex flex-col justify-between p-6 sm:px-8 sm:py-5 lg:px-10 lg:py-6 md:h-full md:overflow-y-auto">
          {/* Top Brand Header */}
          <div className="w-full max-w-[400px] mx-auto flex items-center justify-between gap-3 shrink-0">
            <Link
              to="/"
              className="inline-flex items-center focus:outline-none focus-visible:ring-2 focus-visible:ring-[#166534]/40 rounded-xl transition-transform duration-200 hover:scale-[1.01]"
              title="Go to Vitanex AI Dashboard"
            >
              <VitanexLogo
                size="h-9 w-9 sm:h-10 sm:w-10"
                withText={true}
                showSubtitle={true}
                variant="badge"
                theme="light"
              />
            </Link>

            <Link
              to="/"
              className="text-[11px] font-semibold text-[#166534] hover:text-[#14532D] bg-[#DCFCE7]/70 hover:bg-[#DCFCE7] px-2.5 py-1 rounded-full transition-colors duration-200 shrink-0"
            >
              Dashboard
            </Link>
          </div>

          {/* Vertically Centered Form Area */}
          <div className="w-full max-w-[400px] mx-auto my-auto py-2.5">
            <div className="mb-3.5">
              <h1 className="font-display text-xl sm:text-2xl font-bold tracking-tight text-[#1E293B] leading-tight">
                {heading}
              </h1>
              {subtitle && (
                <p className="mt-1 text-xs sm:text-[13px] text-[#64748B] leading-relaxed">
                  {subtitle}
                </p>
              )}
            </div>

            {children}
          </div>

          {/* Compact Footer */}
          <div className="w-full max-w-[400px] mx-auto pt-2.5 border-t border-slate-100 flex items-center justify-between gap-2 text-[11px] text-[#64748B] shrink-0">
            <span>&copy; {new Date().getFullYear()} Vitanex AI</span>
            <span className="inline-flex items-center gap-1 text-[#166534]/85 font-medium">
              <Leaf className="h-3 w-3 text-[#10B981]" aria-hidden="true" />
              Intelligent Nutrition &amp; Health
            </span>
          </div>
        </div>

        {/* RIGHT SECTION — BOTANICAL VISUAL PRESENTATION */}
        <div className="hidden md:flex relative overflow-hidden bg-gradient-to-br from-[#F2FAF4] via-[#E5F5EA] to-[#DCFCE7] flex-col items-center justify-center px-7 py-8 lg:px-10 lg:py-8 md:h-full">
          {/* Subtle Decorative Botanical Shapes */}
          <div
            className="pointer-events-none absolute -top-16 -right-16 h-60 w-60 rounded-full bg-[#10B981]/10 blur-3xl"
            aria-hidden="true"
          />
          <div
            className="pointer-events-none absolute -bottom-20 -left-16 h-64 w-64 rounded-full bg-[#166534]/8 blur-3xl"
            aria-hidden="true"
          />
          <svg
            className="pointer-events-none absolute inset-0 w-full h-full opacity-[0.05] text-[#166534]"
            viewBox="0 0 600 650"
            fill="none"
            aria-hidden="true"
          >
            <circle cx="300" cy="290" r="200" stroke="currentColor" strokeWidth="1.2" strokeDasharray="6 8" />
            <circle cx="300" cy="290" r="250" stroke="currentColor" strokeWidth="0.8" />
            <path
              d="M65 120 C125 80, 175 110, 160 170 C145 220, 90 220, 65 175 Z"
              fill="currentColor"
            />
            <path
              d="M530 480 C480 440, 435 465, 445 520 C455 570, 510 568, 538 525 Z"
              fill="currentColor"
            />
          </svg>

          {/* Centered Botanical Plant & Motivational Copy */}
          <div className="relative z-10 w-full max-w-sm mx-auto flex flex-col items-center text-center">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-white/80 backdrop-blur-sm border border-[#166534]/12 px-3 py-1 text-[11px] font-semibold text-[#166534] shadow-xs mb-3">
              <Sparkles className="h-3 w-3 text-[#10B981]" aria-hidden="true" />
              Science-Backed Daily Wellness
            </div>

            <div className="relative w-full flex items-center justify-center">
              <img
                src={monsteraImg}
                alt="Monstera plant in a minimal white ceramic pot"
                className="w-auto max-h-[260px] lg:max-h-[320px] object-contain select-none transition-transform duration-700 ease-out hover:scale-[1.02] [mask-image:radial-gradient(closest-side,black_75%,transparent_100%)]"
                loading="eager"
              />
            </div>

            <div className="mt-3 max-w-xs lg:max-w-sm">
              <h2 className="font-display text-xl lg:text-2xl font-bold text-[#166534] tracking-tight leading-snug">
                Small Steps, Healthier Life.
              </h2>
              <p className="mt-1.5 text-xs lg:text-[13px] text-[#475569] leading-relaxed">
                Discover a healthier lifestyle through better nutrition, balanced meals and personalized wellness insights.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
