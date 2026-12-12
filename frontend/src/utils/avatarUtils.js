import maleAvatarImg from '../assets/avatar-male.jpg';
import femaleAvatarImg from '../assets/avatar-female.jpg';
import neutralAvatarImg from '../assets/avatar-neutral.jpg';

export const DEFAULT_AVATAR_ASSETS = Object.freeze({
  male: maleAvatarImg,
  female: femaleAvatarImg,
  neutral: neutralAvatarImg,
});

/**
 * Normalize a saved profile gender string to one of:
 * - 'male'
 * - 'female'
 * - 'neutral' (for 'Other', 'Prefer not to say', empty, null, or unrecognized)
 */
export function normalizeGenderKey(gender) {
  if (typeof gender !== 'string') return 'neutral';
  const normalized = gender.trim().toLowerCase();
  if (normalized === 'male') return 'male';
  if (normalized === 'female') return 'female';
  return 'neutral';
}

/**
 * Return the default bundled avatar image for the normalized gender key.
 */
export function getDefaultAvatarByGender(gender) {
  const key = normalizeGenderKey(gender);
  return DEFAULT_AVATAR_ASSETS[key] || DEFAULT_AVATAR_ASSETS.neutral;
}

/**
 * Resolve the effective avatar for a user profile:
 * 1. Custom uploaded/stored user avatar URL (highest priority, never overwritten)
 * 2. Gender-based default Vitanex AI illustration
 */
export function resolveUserAvatar({ avatarUrl, gender } = {}) {
  const genderKey = normalizeGenderKey(gender);
  const customSrc = typeof avatarUrl === 'string' ? avatarUrl.trim() : '';
  if (customSrc) {
    return {
      src: customSrc,
      isCustom: true,
      genderKey,
    };
  }
  return {
    src: getDefaultAvatarByGender(genderKey),
    isCustom: false,
    genderKey,
  };
}

