/**
 * UTM 파라미터를 관리하고 sessionStorage에 유지하는 유틸리티
 */

const UTM_STORAGE_KEY = 'parvogel_utm_data';
const UTM_PARAMS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term'];

export const saveUtmFromUrl = () => {
  const params = new URLSearchParams(window.location.search);
  const utmData = {};
  let hasUtm = false;

  UTM_PARAMS.forEach(param => {
    const value = params.get(param);
    if (value) {
      utmData[param] = value;
      hasUtm = true;
    }
  });

  if (hasUtm) {
    sessionStorage.setItem(UTM_STORAGE_KEY, JSON.stringify(utmData));
  }
};

export const getStoredUtm = () => {
  const stored = sessionStorage.getItem(UTM_STORAGE_KEY);
  return stored ? JSON.parse(stored) : {};
};

export const clearUtm = () => {
  sessionStorage.removeItem(UTM_STORAGE_KEY);
};
