function localeForMarket(market) {
  return market === "NSE" || market === "BSE" ? "en-IN" : "en-US";
}

function currencyForMarket(currency, market) {
  return currency || (market === "NSE" || market === "BSE" ? "INR" : "USD");
}

function currencySymbol(currency, market) {
  return new Intl.NumberFormat(localeForMarket(market), {
    style: "currency",
    currency: currencyForMarket(currency, market),
    maximumFractionDigits: 0,
  }).formatToParts(0).find((part) => part.type === "currency")?.value || currency || "";
}

export function formatNumber(value, market = "US", maximumFractionDigits = 4) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  return new Intl.NumberFormat(localeForMarket(market), {
    maximumFractionDigits,
  }).format(Number(value));
}

export function formatPrice(value, currency, market = "US") {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  return new Intl.NumberFormat(localeForMarket(market), {
    style: "currency",
    currency: currencyForMarket(currency, market),
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number(value));
}

export function formatMoney(value, currency, market = "US") {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  const amount = Number(value);
  const symbol = currencySymbol(currency, market);
  const absAmount = Math.abs(amount);

  if (market === "NSE" || market === "BSE" || currency === "INR") {
    if (absAmount >= 10_000_000) {
      return `${symbol}${formatNumber(amount / 10_000_000, market, 2)} Cr`;
    }
    if (absAmount >= 100_000) {
      return `${symbol}${formatNumber(amount / 100_000, market, 2)} L`;
    }
    return formatPrice(amount, currency, market);
  }

  for (const [threshold, suffix] of [
    [1_000_000_000_000, "T"],
    [1_000_000_000, "B"],
    [1_000_000, "M"],
    [1_000, "K"],
  ]) {
    if (absAmount >= threshold) {
      return `${symbol}${formatNumber(amount / threshold, market, 2)}${suffix}`;
    }
  }
  return formatPrice(amount, currency, market);
}

export function formatPercent(value, signed = false, market = "US") {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  const number = Number(value);
  const prefix = signed && number > 0 ? "+" : "";
  return `${prefix}${formatNumber(number, market, 2)}%`;
}
