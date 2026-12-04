/**
 * GA4/GTM 이벤트 발송 유틸리티
 */
import { getStoredUtm } from './utmManager';

export const trackOutboundMarketClick = (marketName, buttonLocation) => {
  const utmData = getStoredUtm();
  
  // GA4 Custom Event
  if (window.gtag) {
    window.gtag('event', 'outbound_market_click', {
      'market_name': marketName,
      'button_location': buttonLocation,
      'utm_source': utmData.utm_source || '',
      'utm_medium': utmData.utm_medium || '',
      'utm_campaign': utmData.utm_campaign || '',
      'utm_content': utmData.utm_content || '',
      'utm_term': utmData.utm_term || '',
    });
  }

  // GTM DataLayer
  if (window.dataLayer) {
    window.dataLayer.push({
      event: 'outbound_market_click',
      market_name: marketName,
      button_location: buttonLocation,
      ...utmData
    });
  }

  console.log(`[Analytics] Outbound click tracked: ${marketName} at ${buttonLocation}`, utmData);
};
