import React from 'react';

export type MetaBotStatus = 'idle' | 'working' | 'success' | 'error';

interface MetaBotProps {
    status?: MetaBotStatus;
    size?: number;
    className?: string;
}

export const MetaBot: React.FC<MetaBotProps> = ({
    status = 'idle',
    size = 40,
    className = '',
}) => {
    return (
        <div
            className={`meta-bot-container status-${status} ${className}`}
            style={{
                width: size,
                height: size,
                position: 'relative',
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
            }}
        >
            <svg
                viewBox="0 0 100 100"
                width="100%"
                height="100%"
                xmlns="http://www.w3.org/2000/svg"
                className="meta-bot-svg drop-shadow-md"
            >
                {/* Defs for gradients/filters */}
                <defs>
                    <linearGradient id="blobGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="var(--mascot-body-top, #FFFFFF)" />
                        <stop offset="100%" stopColor="var(--mascot-body-bottom, #F8FAFC)" />
                    </linearGradient>
                    <radialGradient id="blush" cx="50%" cy="50%" r="50%">
                        <stop offset="0%" stopColor="#FF8DA1" stopOpacity="0.8" />
                        <stop offset="100%" stopColor="#FF8DA1" stopOpacity="0" />
                    </radialGradient>
                </defs>

                {/* Soft Marshmallow / Dumpling Body */}
                <rect
                    x="10"
                    y="15"
                    width="80"
                    height="70"
                    rx="35"
                    className="bot-body transition-all duration-300"
                    fill="url(#blobGrad)"
                    stroke="var(--mascot-stroke, #E2E8F0)"
                    strokeWidth="3"
                />

                {/* Cheeks */}
                <ellipse cx="22" cy="55" rx="8" ry="5" fill="url(#blush)" />
                <ellipse cx="78" cy="55" rx="8" ry="5" fill="url(#blush)" />

                {/* Eyes & Mouth Group */}
                <g className="bot-face" fill="var(--primary, #3B82F6)">
                    {status === 'idle' && (
                        <>
                            {/* Big Expressive Anime Eyes */}
                            <ellipse cx="33" cy="44" rx="7" ry="11" className="eye eye-base" />
                            <ellipse cx="67" cy="44" rx="7" ry="11" className="eye eye-base" />
                            {/* Eye Sparkles/Highlights */}
                            <circle cx="31" cy="39" r="2.5" fill="white" />
                            <circle cx="35" cy="48" r="1.5" fill="white" />
                            <circle cx="65" cy="39" r="2.5" fill="white" />
                            <circle cx="69" cy="48" r="1.5" fill="white" />
                            {/* Tiny cute smile (no mustache illusion) */}
                            <path
                                d="M 45 54 Q 50 58 55 54"
                                fill="none"
                                stroke="var(--primary, #3B82F6)"
                                strokeWidth="2.5"
                                strokeLinecap="round"
                            />
                        </>
                    )}

                    {status === 'working' && (
                        <>
                            {/* Searching/Looking around eyes */}
                            <ellipse cx="33" cy="44" rx="7" ry="10" className="eye eye-working" />
                            <ellipse cx="67" cy="44" rx="7" ry="10" className="eye eye-working" />
                            <circle cx="33" cy="40" r="2.5" fill="white" className="eye-working" />
                            <circle cx="67" cy="40" r="2.5" fill="white" className="eye-working" />
                            {/* O-shaped surprised/focused mouth */}
                            <ellipse cx="50" cy="56" rx="3.5" ry="4.5" fill="none" stroke="var(--primary, #3B82F6)" strokeWidth="2.5" />
                            {/* Floating thinking bubbles */}
                            <circle cx="78" cy="18" r="2.5" fill="var(--text-secondary)" className="think-dot d1" />
                            <circle cx="86" cy="12" r="3.5" fill="var(--text-secondary)" className="think-dot d2" />
                            <circle cx="95" cy="8" r="4.5" fill="var(--text-secondary)" className="think-dot d3" />
                        </>
                    )}

                    {status === 'success' && (
                        <>
                            {/* Joyful Starry Eyes */}
                            <path d="M 33 36 L 36 43 L 43 45 L 36 47 L 33 54 L 30 47 L 23 45 L 30 43 Z" fill="#FBBF24" />
                            <path d="M 67 36 L 70 43 L 77 45 L 70 47 L 67 54 L 64 47 L 57 45 L 64 43 Z" fill="#FBBF24" />
                            {/* Big happy open mouth */}
                            <path
                                d="M 42 54 C 42 62, 58 62, 58 54 Z"
                                fill="var(--primary, #3B82F6)"
                            />
                            {/* Tongue */}
                            <path
                                d="M 46 58 Q 50 54 54 58 C 54 62, 46 62, 46 58 Z"
                                fill="#FF8DA1"
                            />
                        </>
                    )}

                    {status === 'error' && (
                        <>
                            {/* Dizzy / Confused Swirl Eyes */}
                            <path d="M 36 42 C 40 46, 30 52, 28 46 C 26 40, 38 38, 38 48 C 38 54, 30 56, 30 56" fill="none" stroke="var(--primary, #3B82F6)" strokeWidth="2.5" strokeLinecap="round" />
                            <path d="M 70 42 C 74 46, 64 52, 62 46 C 60 40, 72 38, 72 48 C 72 54, 64 56, 64 56" fill="none" stroke="var(--primary, #3B82F6)" strokeWidth="2.5" strokeLinecap="round" />
                            {/* Wavy mouth */}
                            <path
                                d="M 43 56 Q 46 53 50 56 T 57 56"
                                fill="none"
                                stroke="var(--primary, #3B82F6)"
                                strokeWidth="2.5"
                                strokeLinecap="round"
                            />
                            {/* Sweat drop */}
                            <path d="M 80 30 Q 84 35 80 40 Q 76 35 80 30 Z" fill="#93C5FD" opacity="0.8" />
                        </>
                    )}
                </g>
            </svg>
        </div>
    );
};
