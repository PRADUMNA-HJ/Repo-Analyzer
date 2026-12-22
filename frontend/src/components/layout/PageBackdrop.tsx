import React from 'react';
import { useTheme } from '../../context/ThemeContext';

interface PageBackdropProps {
  variant: 'landing' | 'workspace';
}

// Deterministic vertical data spikes matching the deep-teal topographic horizon aesthetic
const DATA_SPIKES: Array<{ x: number; topY: number; bottomY: number; delay: string; dur: string; width: number }> = [
  { x: 24, topY: 315, bottomY: 605, delay: '0.0s', dur: '4.2s', width: 2.2 },
  { x: 92, topY: 270, bottomY: 590, delay: '1.1s', dur: '5.0s', width: 2.6 },
  { x: 158, topY: 350, bottomY: 640, delay: '0.5s', dur: '3.8s', width: 2.2 },
  { x: 204, topY: 375, bottomY: 660, delay: '2.0s', dur: '4.6s', width: 2.0 },
  { x: 242, topY: 315, bottomY: 625, delay: '0.8s', dur: '4.0s', width: 2.5 },
  { x: 288, topY: 332, bottomY: 650, delay: '1.7s', dur: '5.2s', width: 2.2 },
  { x: 356, topY: 255, bottomY: 635, delay: '0.3s', dur: '4.4s', width: 2.8 },
  { x: 432, topY: 425, bottomY: 710, delay: '1.4s', dur: '3.9s', width: 2.0 },
  { x: 518, topY: 210, bottomY: 655, delay: '0.6s', dur: '4.8s', width: 3.0 },
  { x: 572, topY: 400, bottomY: 690, delay: '2.3s', dur: '4.1s', width: 2.0 },
  { x: 604, topY: 382, bottomY: 685, delay: '1.0s', dur: '5.1s', width: 2.2 },
  { x: 682, topY: 275, bottomY: 675, delay: '0.2s', dur: '4.5s', width: 2.8 },
  { x: 740, topY: 292, bottomY: 650, delay: '1.9s', dur: '3.7s', width: 2.4 },
  { x: 778, topY: 392, bottomY: 695, delay: '0.9s', dur: '4.9s', width: 2.0 },
  { x: 848, topY: 230, bottomY: 655, delay: '1.5s', dur: '4.3s', width: 3.0 },
  { x: 902, topY: 395, bottomY: 690, delay: '0.4s', dur: '5.3s', width: 2.1 },
  { x: 966, topY: 332, bottomY: 660, delay: '2.1s', dur: '4.0s', width: 2.4 },
  { x: 1034, topY: 325, bottomY: 670, delay: '1.2s', dur: '4.7s', width: 2.4 },
  { x: 1094, topY: 418, bottomY: 705, delay: '0.7s', dur: '3.8s', width: 2.0 },
  { x: 1138, topY: 408, bottomY: 695, delay: '1.8s', dur: '4.6s', width: 2.0 },
  { x: 1218, topY: 315, bottomY: 665, delay: '0.1s', dur: '4.4s', width: 2.6 },
  { x: 1308, topY: 350, bottomY: 645, delay: '1.6s', dur: '5.0s', width: 2.3 },
  { x: 1344, topY: 398, bottomY: 685, delay: '2.4s', dur: '4.1s', width: 2.0 },
  { x: 1412, topY: 222, bottomY: 615, delay: '0.5s', dur: '4.8s', width: 2.8 },
];

// Flowing organic topographic contour waves across the lower half
const CONTOUR_PATHS: string[] = [
  'M -40 590 C 120 560, 210 620, 360 580 S 620 520, 780 575 S 1060 615, 1240 565 S 1390 545, 1480 575',
  'M -40 618 C 90 580, 230 645, 390 600 S 640 548, 810 605 S 1080 650, 1260 588 S 1400 575, 1480 608',
  'M -40 646 C 140 605, 250 675, 420 624 S 680 578, 845 636 S 1100 680, 1280 618 S 1410 602, 1480 642',
  'M -40 678 C 110 640, 280 715, 455 654 S 710 608, 875 668 S 1125 712, 1300 648 S 1420 638, 1480 676',
  'M -40 712 C 160 668, 300 748, 490 684 S 735 638, 905 704 S 1150 742, 1320 680 S 1430 665, 1480 708',
  'M -40 748 C 130 705, 325 782, 520 718 S 765 675, 935 738 S 1175 776, 1345 712 S 1440 705, 1480 745',
  'M -40 784 C 175 740, 345 815, 550 752 S 790 710, 968 776 S 1200 812, 1368 746 S 1445 738, 1480 782',
  'M -40 822 C 155 780, 375 848, 585 788 S 820 746, 1002 812 S 1225 846, 1390 782 S 1455 778, 1480 822',
  'M -40 860 C 190 816, 405 882, 620 826 S 850 785, 1035 852 S 1255 882, 1412 818 S 1460 816, 1480 860',
  'M 80 660 C 190 620, 290 695, 430 650 S 690 595, 860 655 S 1130 695, 1295 635',
  'M 140 730 C 260 685, 385 765, 565 705 S 825 655, 1015 725 S 1245 760, 1415 695',
];

export const PageBackdrop: React.FC<PageBackdropProps> = ({ variant }) => {
  const { theme } = useTheme();

  if (variant === 'landing') {
    if (theme === 'light') {
      // Soft calm coastal teal-sage-peach daylight horizon for light mode landing page
      return (
        <div
          aria-hidden="true"
          className="reposcope-landing-backdrop-light pointer-events-none fixed inset-0 z-0 overflow-hidden"
        >
          <svg
            className="absolute inset-0 w-full h-full object-cover opacity-55"
            viewBox="0 0 1440 900"
            preserveAspectRatio="xMidYMax slice"
            xmlns="http://www.w3.org/2000/svg"
          >
            <defs>
              <linearGradient id="rs-spike-grad-light" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#0E7490" stopOpacity="0.9" />
                <stop offset="45%" stopColor="#14B8A6" stopOpacity="0.5" />
                <stop offset="100%" stopColor="#99F6E4" stopOpacity="0" />
              </linearGradient>
              <linearGradient id="rs-contour-grad-light" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#0F766E" stopOpacity="0.18" />
                <stop offset="50%" stopColor="#0E7490" stopOpacity="0.45" />
                <stop offset="100%" stopColor="#D97706" stopOpacity="0.24" />
              </linearGradient>
            </defs>
            <g className="reposcope-contour-drift" fill="none" stroke="url(#rs-contour-grad-light)">
              {CONTOUR_PATHS.map((d, idx) => (
                <path key={idx} d={d} strokeWidth={idx % 3 === 0 ? 1.4 : 0.95} />
              ))}
            </g>
            <g>
              {DATA_SPIKES.map((s, idx) => (
                <g
                  key={idx}
                  className="reposcope-spike-pulse"
                  style={{ animationDelay: s.delay, animationDuration: s.dur }}
                >
                  <line
                    x1={s.x}
                    y1={s.topY}
                    x2={s.x}
                    y2={s.bottomY}
                    stroke="url(#rs-spike-grad-light)"
                    strokeWidth={s.width}
                    strokeLinecap="round"
                  />
                  <circle cx={s.x} cy={s.topY} r={s.width * 0.9} fill="#0E7490" />
                </g>
              ))}
            </g>
          </svg>
          <div className="reposcope-workspace-grain absolute inset-0" />
        </div>
      );
    }

    return (
      <div
        aria-hidden="true"
        className="reposcope-landing-backdrop pointer-events-none fixed inset-0 z-0 overflow-hidden"
      >
        {/* Subtle horizon radial ambient glow */}
        <div className="reposcope-landing-glow absolute inset-0" />

        {/* Flowing cyan topographic contour field & vertical luminous data spikes */}
        <svg
          className="absolute inset-0 w-full h-full object-cover"
          viewBox="0 0 1440 900"
          preserveAspectRatio="xMidYMax slice"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <linearGradient id="rs-spike-grad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#9CF4FF" stopOpacity="1" />
              <stop offset="10%" stopColor="#22D3EE" stopOpacity="0.95" />
              <stop offset="48%" stopColor="#0EA5C6" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#043A4B" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="rs-contour-grad" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#0C4A5E" stopOpacity="0.18" />
              <stop offset="28%" stopColor="#22D3EE" stopOpacity="0.52" />
              <stop offset="52%" stopColor="#67E8F9" stopOpacity="0.6" />
              <stop offset="78%" stopColor="#14B8C4" stopOpacity="0.42" />
              <stop offset="100%" stopColor="#0B3B4D" stopOpacity="0.18" />
            </linearGradient>
            <filter id="rs-tip-glow" x="-300%" y="-80%" width="700%" height="260%">
              <feGaussianBlur stdDeviation="2.6" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Soft horizon basin wash */}
          <ellipse cx="720" cy="690" rx="640" ry="200" fill="#0B5368" fillOpacity="0.18" />

          {/* Topographic contour lines */}
          <g className="reposcope-contour-drift" fill="none" stroke="url(#rs-contour-grad)">
            {CONTOUR_PATHS.map((d, idx) => (
              <path
                key={idx}
                d={d}
                strokeWidth={idx % 3 === 0 ? 1.35 : 0.9}
                strokeOpacity={Math.max(0.22, 0.72 - idx * 0.035)}
              />
            ))}
          </g>

          {/* Vertical glowing data signal spikes */}
          <g>
            {DATA_SPIKES.map((s, idx) => (
              <g
                key={idx}
                className="reposcope-spike-pulse"
                style={{ animationDelay: s.delay, animationDuration: s.dur }}
              >
                <line
                  x1={s.x}
                  y1={s.topY}
                  x2={s.x}
                  y2={s.bottomY}
                  stroke="url(#rs-spike-grad)"
                  strokeWidth={s.width}
                  strokeLinecap="round"
                />
                {/* Crisp luminous cyan-white top tip */}
                <line
                  x1={s.x}
                  y1={s.topY}
                  x2={s.x}
                  y2={s.topY + 26}
                  stroke="#B8FAFF"
                  strokeWidth={s.width + 0.5}
                  strokeLinecap="round"
                  filter="url(#rs-tip-glow)"
                />
                <circle
                  cx={s.x}
                  cy={s.topY}
                  r={s.width * 0.9}
                  fill="#E0FDFF"
                  filter="url(#rs-tip-glow)"
                />
              </g>
            ))}
          </g>
        </svg>

        {/* Subtle dark vignette at very top for ultra-sharp hero typography */}
        <div
          className="absolute inset-0"
          style={{
            background:
              'linear-gradient(180deg, rgba(1,8,13,0.68) 0%, rgba(1,8,13,0.18) 38%, rgba(1,10,16,0.08) 70%, rgba(1,7,11,0.55) 100%)',
          }}
        />
      </div>
    );
  }

  // Non-landing workspace pages
  if (theme === 'dark') {
    return (
      <div
        aria-hidden="true"
        className="reposcope-workspace-backdrop-dark pointer-events-none fixed inset-0 z-0 overflow-hidden"
      >
        <div className="reposcope-workspace-mesh-dark absolute inset-0" />
        <div className="reposcope-workspace-grain absolute inset-0 opacity-15" />
      </div>
    );
  }

  // Light mode non-landing: calmed brightness with soft orange + pale sage green + rose pink + lavender
  return (
    <div
      aria-hidden="true"
      className="reposcope-workspace-backdrop pointer-events-none fixed inset-0 z-0 overflow-hidden"
    >
      <div className="reposcope-workspace-mesh absolute inset-0" />
      <div className="reposcope-workspace-grain absolute inset-0" />
    </div>
  );
};
