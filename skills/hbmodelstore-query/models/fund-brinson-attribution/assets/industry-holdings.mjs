// Data-only drawing unit shared by the website and standalone Skill output.
import { prepareOption } from '../../../assets/charts/style.mjs';
import { numeric, formatPercent } from './brinson-renderer.mjs';

export const industryHoldingColumns = [
  ['行业', 'industry_name'], ['市场', 'grouping_market'], ['分类体系', 'industry_scheme'],
  ['股票数', 'security_count'], ['占基金净值', 'portfolio_nav_weight'],
  ['持仓收益贡献', 'actual_return_contribution'],
];

export function industryMarketLabel(market) {
  return ({ A: 'A股', A_SHARE: 'A股', HK: '港股', A_HK: 'A股及港股', NQ: '新三板' })[market] ?? market ?? '—';
}

export function industrySchemeLabel(scheme) {
  return ({ sw2014: '申万2014', sw2021: '申万2021' })[scheme?.toLowerCase()] ?? scheme ?? '—';
}

export function industryHoldingKey(row) {
  return row.grouping_key ?? `unclassified:${row.grouping_market}`;
}

export function industryHoldingLabel(row) {
  // Retained HK groups need the marker even when other groups have merged.
  // Labels do not change the underlying classification or aggregation key.
  const name = (row.industry_name ?? '未分类').replace(/\s*[（(]SW港股[)）]$/i, '');
  return row.grouping_market === 'HK' ? `${name}（SW港股）` : name;
}

export function industryHoldingRows(rows, query = '', field = 'portfolio_nav_weight', descending = true) {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return rows.filter(row => terms.every(term => [industryHoldingLabel(row), row.industry_code,
    industryMarketLabel(row.grouping_market), industrySchemeLabel(row.industry_scheme)]
    .join(' ').toLowerCase().includes(term))).sort((a, b) => {
    const text = ['industry_name', 'grouping_market', 'industry_scheme'].includes(field);
    const left = text ? a[field] : numeric(a[field]);
    const right = text ? b[field] : numeric(b[field]);
    if (left == null) return right == null ? 0 : 1;
    if (right == null) return -1;
    const order = text ? String(left).localeCompare(String(right), 'zh-CN') : left - right;
    return descending ? -order : order;
  });
}

export function industryHoldingsOption(rows, { dark = false } = {}) {
  const top = industryHoldingRows(rows).slice(0, 10);
  const splitMarkets = top.length > 0 && top.every(row => row.market_weights != null);
  const markets = [
    { key: 'A_SHARE', name: 'A股', color: '#d80012' },
    { key: 'HK', name: '港股', color: dark ? '#91a9ca' : '#225395' },
    { key: 'OTHER', name: '其他市场', color: dark ? '#bfbfbf' : '#7f7f7f' },
  ];
  const marketWeight = (row, key) => key === 'OTHER'
    ? Object.entries(row.market_weights).filter(([market]) => !['A_SHARE', 'HK'].includes(market))
      .reduce((sum, [, value]) => sum + Number(value), 0)
    : Number(row.market_weights[key] ?? 0);
  const visibleMarkets = splitMarkets
    ? markets.filter(market => top.some(row => marketWeight(row, market.key) !== 0)) : [];
  return prepareOption({
    animation: false,
    aria: { enabled: true, description: '期初股票持仓中权重最高的十个行业，占基金净值。' },
    grid: { left: 12, right: 18, top: 10, bottom: splitMarkets ? 52 : 24, containLabel: true },
    legend: splitMarkets ? { bottom: 0, data: visibleMarkets.map(market => market.name) } : undefined,
    tooltip: { trigger: 'axis', confine: true, renderMode: 'richText', valueFormatter: value => formatPercent(Number(value) / 100),
      formatter: params => {
        const row = top[(Array.isArray(params) ? params[0] : params)?.dataIndex];
        return row ? [industryHoldingLabel(row), `市场：${industryMarketLabel(row.grouping_market)}`,
          `分类：${industrySchemeLabel(row.industry_scheme)}`,
          ...(splitMarkets ? visibleMarkets.map(market => `${market.name}：${formatPercent(marketWeight(row, market.key))}`) : []),
          `占基金净值合计：${formatPercent(row.portfolio_nav_weight)}`].join('\n') : '';
      } },
    xAxis: { type: 'value', axisLabel: { formatter: value => `${value}%` } },
    yAxis: { type: 'category', inverse: true, data: top.map(industryHoldingLabel), splitLine: { show: false } },
    series: splitMarkets ? visibleMarkets.map(market => ({
      type: 'bar', name: market.name, stack: 'industry-weight', barWidth: 16,
      itemStyle: { color: market.color },
      data: top.map(row => marketWeight(row, market.key) * 100),
    })) : [{ type: 'bar', name: '占基金净值', barWidth: 16,
      itemStyle: { color: ({ dataIndex }) => top[dataIndex]?.grouping_market === 'HK'
        ? (dark ? '#91a9ca' : '#225395') : '#d80012' },
      data: top.map(row => { const value = numeric(row.portfolio_nav_weight); return value == null ? null : value * 100; }) }],
  }, { dark, layout: 'preserve', colorMode: 'preserve' }).option;
}

export function renderIndustryHoldingsChart({ echarts, root, rows, dark = false }) {
  const chart = echarts.init(root, undefined, { renderer: 'canvas' });
  chart.setOption(industryHoldingsOption(rows, { dark }));
  const observer = new ResizeObserver(() => chart.resize());
  observer.observe(root);
  return () => { observer.disconnect(); chart.dispose(); };
}
