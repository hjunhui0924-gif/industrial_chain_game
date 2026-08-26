export function decimalNumber(value) {
  const num = Number(value || 0);
  return Number.isFinite(num) ? num : 0;
}

export function formatMoney(value) {
  return `¥${decimalNumber(value).toLocaleString("zh-CN", {
    maximumFractionDigits: 2,
  })}`;
}

export function formatMoneyCompact(value) {
  const num = decimalNumber(value);
  const abs = Math.abs(num);
  if (abs >= 1e8) {
    return `¥${(num / 1e8).toLocaleString("zh-CN", { maximumFractionDigits: 2 })}亿`;
  }
  if (abs >= 1e4) {
    return `¥${(num / 1e4).toLocaleString("zh-CN", { maximumFractionDigits: 2 })}万`;
  }
  return formatMoney(num);
}

export function formatQuantity(value, unit = "个") {
  return `${decimalNumber(value).toLocaleString("zh-CN", {
    maximumFractionDigits: 4,
  })} ${unit}`;
}

export function formatQuantityCompact(value, unit = "个") {
  const num = decimalNumber(value);
  const abs = Math.abs(num);
  if (abs >= 1e8) {
    return `${(num / 1e8).toLocaleString("zh-CN", { maximumFractionDigits: 2 })}亿${unit}`;
  }
  if (abs >= 1e4) {
    return `${(num / 1e4).toLocaleString("zh-CN", { maximumFractionDigits: 2 })}万${unit}`;
  }
  return formatQuantity(num, unit);
}

export function formatPercent(value) {
  return `${(decimalNumber(value) * 100).toFixed(0)}%`;
}

export function formatSignedMoney(value) {
  const num = decimalNumber(value);
  const sign = num > 0 ? "+" : "";
  return `${sign}${formatMoneyCompact(num)}`;
}

export function tierLabel(tier) {
  return {
    upstream: "上游",
    midstream: "中游",
    downstream: "下游",
    foreign: "外资",
  }[tier] || tier;
}

export function strategyLabel(strategy) {
  return {
    conservative: "稳健型",
    aggressive: "激进型",
    rd_focused: "研发型",
  }[strategy] || strategy;
}

export function statusLabel(status) {
  return {
    running: "运行中",
    distressed: "预警",
    bankrupt: "已破产",
  }[status] || status;
}

export function escapeHtml(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
