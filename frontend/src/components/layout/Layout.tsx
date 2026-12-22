import React from 'react';
import { useLocation } from 'react-router-dom';
import { Navbar } from './Navbar';
import { Footer } from './Footer';
import { PageBackdrop } from './PageBackdrop';
import { useTheme } from '../../context/ThemeContext';

interface LayoutProps {
  children: React.ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({ children }) => {
  const { pathname } = useLocation();
  const { theme } = useTheme();
  const isLanding = pathname === '/';
  const isLight = theme === 'light';

  const themeClass = isLanding
    ? isLight
      ? 'landing-light-theme bg-[#E8EFEA] text-[#132C38] selection:bg-teal-500/25 selection:text-[#0F2A33]'
      : 'bg-[#01090E] text-slate-100 selection:bg-cyan-500/30 selection:text-cyan-100'
    : isLight
    ? 'workspace-light-theme bg-[#EED4CB] text-[#132C38] selection:bg-teal-500/25 selection:text-[#0F2A33]'
    : 'workspace-dark-theme bg-[#0B0D1C] text-slate-100 selection:bg-purple-500/30 selection:text-white';

  return (
    <div className={`relative flex flex-col min-h-screen overflow-x-clip transition-colors duration-300 ${themeClass}`}>
      <PageBackdrop variant={isLanding ? 'landing' : 'workspace'} />
      <div className="relative z-10 flex flex-col min-h-screen">
        <Navbar />
        <main className="flex-1 pt-20">
          {children}
        </main>
        <Footer />
      </div>
    </div>
  );
};

