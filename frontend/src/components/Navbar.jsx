import React, { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, Calendar, Menu, ChevronRight, Sparkles, LogOut, UserCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from './Toast';
import ProfileAvatar from './ProfileAvatar';

export default function Navbar({ pageTitle, onMenuClick }) {
  const { user, profile, logout } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [notifOpen, setNotifOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const notifRef = useRef(null);
  const userMenuRef = useRef(null);

  const displayName = profile?.fullName || user?.full_name || user?.email || 'Member';
  const displayGoal = profile?.healthGoal || 'Health & Nutrition';
  const avatarInitial = displayName.charAt(0).toUpperCase();

  const formattedDate = new Intl.DateTimeFormat('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date());

  useEffect(() => {
    function handleClickOutside(event) {
      if (notifRef.current && !notifRef.current.contains(event.target)) {
        setNotifOpen(false);
      }
      if (userMenuRef.current && !userMenuRef.current.contains(event.target)) {
        setUserMenuOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleLogout = async () => {
    setUserMenuOpen(false);
    await logout();
    showToast({
      title: 'Signed Out',
      message: 'You have been securely logged out of Vitanex AI.',
      type: 'info',
    });
    navigate('/login', { replace: true });
  };

  return (
    <header className="sticky top-0 z-30 bg-[#FAF8F0]/85 backdrop-blur-md border-b border-[#176B38]/10 px-4 sm:px-6 lg:px-8 py-3.5 transition-colors">
      <div className="flex items-center justify-between gap-4">
        {/* Left: Mobile Toggle & Breadcrumb / Page Title */}
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onMenuClick}
            className="inline-flex items-center justify-center rounded-2xl p-2.5 text-[#202B25] hover:bg-[#DDF5D9]/60 hover:text-[#176B38] lg:hidden transition-colors"
            aria-label="Open navigation menu"
          >
            <Menu className="h-5 w-5" />
          </button>

          <div className="min-w-0">
            <div className="hidden sm:flex items-center gap-1.5 text-xs text-slate-400">
              <span className="hover:text-[#176B38] transition-colors cursor-default">Vitanex AI</span>
              <ChevronRight className="h-3.5 w-3.5 text-slate-300" />
              <span className="text-[#176B38] font-semibold truncate">{pageTitle}</span>
            </div>
            <h1 className="text-xl sm:text-2xl font-bold text-[#202B25] font-display tracking-tight truncate">
              {pageTitle}
            </h1>
          </div>
        </div>

        {/* Right: Date, Notification Bell, Authenticated User Menu & Logout */}
        <div className="flex items-center gap-2.5 sm:gap-4 shrink-0">
          {/* Current Date Pill */}
          <div className="hidden md:flex items-center gap-2 rounded-2xl bg-white/80 border border-[#176B38]/10 px-3.5 py-2 text-xs font-semibold text-[#202B25] shadow-sm">
            <Calendar className="h-3.5 w-3.5 text-[#176B38]" />
            <span>{formattedDate}</span>
          </div>

          {/* Notification Icon */}
          <div className="relative" ref={notifRef}>
            <button
              type="button"
              onClick={() => setNotifOpen((prev) => !prev)}
              className="relative flex h-10 w-10 items-center justify-center rounded-2xl border border-[#176B38]/15 bg-white/90 text-[#202B25] hover:bg-[#DDF5D9]/50 hover:text-[#176B38] shadow-sm transition-all duration-200 cursor-pointer"
              aria-label="View notifications"
            >
              <Bell className="h-4.5 w-4.5" />
            </button>

            {notifOpen && (
              <div className="absolute right-0 mt-2 w-72 rounded-3xl bg-white/95 backdrop-blur-md border border-[#176B38]/15 shadow-2xl overflow-hidden z-40">
                <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100 bg-[#FAF8F0]">
                  <span className="text-sm font-bold text-[#202B25]">Notifications</span>
                </div>
                <div className="px-5 py-6 text-center">
                  <p className="text-xs font-medium text-slate-500">
                    No new notifications at the moment.
                  </p>
                </div>
              </div>
            )}
          </div>

          {/* Authenticated User Profile Menu & Logout */}
          <div className="relative pl-2 sm:pl-3 sm:border-l border-[#176B38]/15" ref={userMenuRef}>
            <button
              type="button"
              onClick={() => setUserMenuOpen((prev) => !prev)}
              className="flex items-center gap-3 rounded-2xl p-1 hover:bg-[#DDF5D9]/40 transition-colors cursor-pointer text-left"
              aria-label="Account menu"
            >
              <ProfileAvatar
                gender={profile?.gender}
                avatarUrl={profile?.avatarUrl}
                name={displayName}
                sizeClass="h-10 w-10"
                className="shadow-sm"
              />
              <div className="hidden sm:block text-left max-w-[160px]">
                <p className="text-sm font-bold text-[#202B25] leading-tight truncate">
                  {displayName}
                </p>
                <p className="text-[11px] font-medium text-[#176B38] leading-tight mt-0.5 flex items-center gap-1 truncate">
                  <Sparkles className="h-2.5 w-2.5 shrink-0" />
                  <span className="truncate">{displayGoal}</span>
                </p>
              </div>
            </button>

            {userMenuOpen && (
              <div className="absolute right-0 mt-2 w-56 rounded-2xl bg-white border border-[#176B38]/15 shadow-xl overflow-hidden z-40 py-1.5">
                <div className="px-4 py-2.5 border-b border-slate-100">
                  <p className="text-xs font-bold text-[#1E293B] truncate">{displayName}</p>
                  <p className="text-[11px] text-[#64748B] truncate">{user?.email}</p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setUserMenuOpen(false);
                    navigate('/health-profile');
                  }}
                  className="w-full flex items-center gap-2.5 px-4 py-2.5 text-xs font-semibold text-[#1E293B] hover:bg-[#F8FAF7] hover:text-[#166534] transition-colors cursor-pointer"
                >
                  <UserCheck className="h-4 w-4 text-[#176B38]" />
                  <span>Health Profile</span>
                </button>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2.5 px-4 py-2.5 text-xs font-semibold text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                >
                  <LogOut className="h-4 w-4" />
                  <span>Logout</span>
                </button>
              </div>
            )}
          </div>

          {/* Direct Quick Logout Button on Desktop */}
          <button
            type="button"
            onClick={handleLogout}
            title="Sign out of Vitanex AI"
            className="hidden md:inline-flex items-center gap-1.5 rounded-2xl border border-[#176B38]/15 bg-white/90 hover:bg-rose-50 hover:border-rose-200 hover:text-rose-600 px-3 py-2 text-xs font-semibold text-[#64748B] shadow-sm transition-all cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Logout</span>
          </button>
        </div>
      </div>
    </header>
  );
}
