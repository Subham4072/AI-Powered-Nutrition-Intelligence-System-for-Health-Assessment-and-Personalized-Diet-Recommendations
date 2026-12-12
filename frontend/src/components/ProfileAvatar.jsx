import React, { useEffect, useState } from 'react';
import { User } from 'lucide-react';
import { getDefaultAvatarByGender, resolveUserAvatar } from '../utils/avatarUtils';

/**
 * Reusable circular user avatar component used consistently across Vitanex AI.
 * Prioritizes custom uploaded profile images when present, otherwise selects
 * the Vitanex AI Male / Female / Neutral default illustration from saved gender,
 * with graceful fallback if an image asset fails to load.
 */
export default function ProfileAvatar({
  gender,
  avatarUrl,
  name = 'Member',
  sizeClass = 'h-10 w-10',
  className = '',
  imgClassName = '',
  alt,
}) {
  const resolved = resolveUserAvatar({ avatarUrl, gender });
  const [customFailed, setCustomFailed] = useState(false);
  const [defaultFailed, setDefaultFailed] = useState(false);

  // Reset image error flags whenever avatar inputs change (e.g., gender updated on save)
  useEffect(() => {
    setCustomFailed(false);
    setDefaultFailed(false);
  }, [resolved.src, gender, avatarUrl]);

  const activeSrc =
    resolved.isCustom && !customFailed
      ? resolved.src
      : !defaultFailed
      ? getDefaultAvatarByGender(gender)
      : null;

  const initial = (typeof name === 'string' && name.trim() ? name.trim().charAt(0) : 'M').toUpperCase();
  const label = alt || `Profile avatar for ${name || 'Member'}`;

  return (
    <div
      className={`relative inline-flex items-center justify-center rounded-full overflow-hidden shrink-0 bg-[#DCFCE7] border border-[#166534]/20 select-none ${sizeClass} ${className}`}
      aria-label={label}
    >
      {activeSrc ? (
        <img
          src={activeSrc}
          alt={label}
          className={`h-full w-full object-cover object-top ${imgClassName}`}
          onError={() => {
            if (resolved.isCustom && !customFailed) {
              setCustomFailed(true);
            } else {
              setDefaultFailed(true);
            }
          }}
        />
      ) : (
        <span className="flex h-full w-full items-center justify-center text-[#166534] font-bold">
          {initial || <User className="h-1/2 w-1/2" aria-hidden="true" />}
        </span>
      )}
    </div>
  );
}

