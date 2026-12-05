// Presentation only: values and historical membership come from industry_securities.py.
import { prepareOption } from '../../../assets/charts/style.mjs';

export { INDUSTRY_RANKING_COLUMNS as INDUSTRY_COLUMNS, industryTotal } from './analysis-tables.mjs';
export const HOLDING_COLUMNS = Object.freeze([
  ['代码', 'security_code'], ['名称', 'security_name'], ['市场', 'market_code'],
  ['平均持仓权重', 'average_holding_nav_weight'],
  ['持仓拟合收益贡献', 'linked_fitted_contribution'], ['选股贡献', 'linked_selection_contribution'],
]);
export const marketLabel = market => ({ A_HK: 'A/H合并', A_SHARE: 'A股', HK: '港股' })[market] ?? market;
export const industryKey = row => JSON.stringify([row.market_code, row.industry_standard, row.industry_code]);
export const percent = value => value == null || value === '' || !Number.isFinite(Number(value)) ? '' : `${(Number(value) * 100).toFixed(2)}%`;
export function sortedRows(rows, key, descending = true) {
  return [...rows].sort((a, b) => {
    if (a[key] == null) return b[key] == null ? 0 : 1;
    if (b[key] == null) return -1;
    const order = typeof a[key] === 'string' ? a[key].localeCompare(b[key], 'zh-CN', { numeric: true }) : a[key] - b[key];
    return descending ? -order : order;
  });
}
export function holdingPage(rows, query, key, descending, page, pageSize = 20) {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const filtered = sortedRows(rows.filter(row => terms.every(term =>
    `${row.security_code} ${row.security_name}`.toLowerCase().includes(term))), key, descending);
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.max(1, Math.min(page, pageCount));
  return { rows: filtered.slice((current - 1) * pageSize, current * pageSize), page: current, pageCount, total: filtered.length };
}
/** @param {any[]} rows @param {{dark?: boolean, selectedKey?: string | null}} options */
export function industryOverviewOption(rows, { dark = false, selectedKey = null } = {}) {
  const ranked = [...rows].sort((a, b) => Math.max(Math.abs(b.linked_allocation_contribution), Math.abs(b.linked_selection_contribution))
    - Math.max(Math.abs(a.linked_allocation_contribution), Math.abs(a.linked_selection_contribution)));
  const colors = dark ? ['#91a9ca', '#ec8089'] : ['#225395', '#d80012'];
  const series = [['配置贡献', 'linked_allocation_contribution'], ['选股贡献', 'linked_selection_contribution']];
  return prepareOption({
    backgroundColor: 'transparent', aria: { enabled: true, description: '各行业的配置与选股贡献，点击条形查看行业内个股。' },
    grid: { left: 94, right: 16, top: 12, bottom: 54 },
    tooltip: { trigger: 'axis', confine: true, axisPointer: { type: 'shadow' }, valueFormatter: value => `${Number(value).toFixed(2)}%` },
    legend: { bottom: 0, data: series.map(([name]) => name) },
    xAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
    yAxis: { type: 'category', inverse: true, triggerEvent: true, data: ranked.map(row => row.name) },
    series: series.map(([name, field], index) => ({ name, type: 'bar', barMaxWidth: 10, itemStyle: { color: colors[index] },
      data: ranked.map(row => ({ value: row[field] == null ? null : row[field] * 100, industryKey: industryKey(row),
        itemStyle: { opacity: selectedKey && industryKey(row) !== selectedKey ? 0.65 : 1 } })),
    })),
  }, { dark, barHover: 'native' }).option;
}
export function benchmarkOption(rows, { dark = false } = {}) {
  const markets = ['A_SHARE', 'HK'].filter(market => rows.some(row => row.returns[market] != null));
  return prepareOption({
    backgroundColor: 'transparent', aria: { enabled: true, description: '各半年期行业基准收益，A股与港股分别展示。' },
    grid: { left: 55, right: 16, top: 16, bottom: 60 },
    tooltip: { trigger: 'axis', confine: true, axisPointer: { type: 'shadow' }, valueFormatter: value => `${Number(value).toFixed(2)}%` },
    legend: { bottom: 0 },
    xAxis: { type: 'category', data: rows.map(row => `${row.period_end.slice(0, 4)}H${row.period_end.slice(5, 7) === '06' ? 1 : 2}`) },
    yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
    series: markets.map((market, index) => ({ name: `${marketLabel(market)}行业基准`, type: 'bar', barMaxWidth: 28,
      itemStyle: { color: (dark ? ['#bfbfbf', '#91a9ca'] : ['#7f7f7f', '#225395'])[index] },
      data: rows.map(row => row.returns[market] == null ? null : row.returns[market] * 100),
    })),
  }, { dark, barHover: 'native' }).option;
}
