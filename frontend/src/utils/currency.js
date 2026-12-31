export function currencySymbol(market, symbol = '') {
  const s = (symbol || '').toUpperCase()
  if (market === 'NSE' || market === 'BSE' || s.endsWith('.NS') || s.endsWith('.BO')) {
    return '₹'
  }
  return '$'
}
