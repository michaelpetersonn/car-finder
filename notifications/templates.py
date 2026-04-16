from __future__ import annotations

import json
from db.models import Listing


def format_price(price: int) -> str:
    if price <= 0:
        return "Call for price"
    return f"${price:,}"


def format_mileage(mileage) -> str:
    if mileage is None or mileage <= 0:
        return "N/A"
    return f"{mileage:,} mi"


def render_listing_text(listing: Listing) -> str:
    return (
        f"  {listing.title}\n"
        f"  Price: {format_price(listing.price)} | "
        f"Mileage: {format_mileage(listing.mileage)} | "
        f"Location: {listing.location or 'N/A'}\n"
        f"  Source: {listing.source} | {listing.url}\n"
    )


def render_email_html(listings: list[Listing], date_str: str) -> str:
    """Render an interactive HTML report with price/mileage/source filters."""
    listings_json = json.dumps([
        {
            "title": l.title,
            "price": l.price or 0,
            "mileage": l.mileage or 0,
            "year": l.year or 0,
            "make": l.make or "",
            "model": l.model or "",
            "location": l.location or "N/A",
            "source": l.source.replace("autotempest:", ""),
            "url": l.url,
            "image_url": l.image_url or "",
        }
        for l in listings
    ])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Car Finder — {len(listings)} Listings</title>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f0f2f5; color: #1a1a1a; }}

  .header {{ background: #1a73e8; color: white; padding: 20px 24px; position: sticky; top: 0; z-index: 100; }}
  .header h1 {{ font-size: 22px; margin-bottom: 4px; }}
  .header p {{ color: #d4e4ff; font-size: 14px; }}

  .filters {{ background: white; padding: 16px 24px; border-bottom: 1px solid #e0e0e0; position: sticky; top: 68px; z-index: 99; display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-end; }}
  .filter-group {{ display: flex; flex-direction: column; gap: 4px; }}
  .filter-group label {{ font-size: 12px; font-weight: 600; color: #555; text-transform: uppercase; letter-spacing: 0.5px; }}
  .filter-group select, .filter-group input {{ padding: 8px 12px; border: 1px solid #d0d0d0; border-radius: 6px; font-size: 14px; background: white; }}
  .filter-group input[type=range] {{ width: 160px; padding: 4px 0; }}
  .range-value {{ font-size: 13px; color: #1a73e8; font-weight: 600; min-width: 80px; }}

  .stats {{ padding: 12px 24px; background: #f8f9fa; border-bottom: 1px solid #e0e0e0; font-size: 13px; color: #666; }}
  .stats span {{ font-weight: 600; color: #1a73e8; }}

  .listings {{ max-width: 900px; margin: 0 auto; padding: 16px; }}
  .card {{ background: white; border-radius: 8px; margin-bottom: 12px; overflow: hidden; display: flex; border: 1px solid #e0e0e0; transition: box-shadow 0.2s; }}
  .card:hover {{ box-shadow: 0 2px 12px rgba(0,0,0,0.1); }}
  .card-img {{ width: 140px; min-height: 105px; background: #e8e8e8; flex-shrink: 0; object-fit: cover; }}
  .card-body {{ padding: 12px 16px; flex: 1; min-width: 0; }}
  .card-source {{ display: inline-block; background: #e8f0fe; color: #1a73e8; font-size: 11px; padding: 2px 8px; border-radius: 3px; margin-bottom: 4px; }}
  .card-title {{ font-size: 16px; margin: 4px 0 8px; }}
  .card-title a {{ color: #1a1a1a; text-decoration: none; }}
  .card-title a:hover {{ color: #1a73e8; }}
  .card-details {{ display: flex; gap: 16px; font-size: 14px; color: #444; flex-wrap: wrap; }}
  .card-price {{ color: #1a8917; font-weight: 700; font-size: 18px; }}
  .card-mileage {{ color: #555; }}
  .card-location {{ color: #888; }}
  .hidden {{ display: none !important; }}

  .no-results {{ text-align: center; padding: 60px 20px; color: #888; font-size: 16px; }}

  .sort-btn {{ padding: 8px 14px; border: 1px solid #d0d0d0; border-radius: 6px; font-size: 13px; background: white; cursor: pointer; }}
  .sort-btn.active {{ background: #1a73e8; color: white; border-color: #1a73e8; }}

  @media (max-width: 600px) {{
    .card {{ flex-direction: column; }}
    .card-img {{ width: 100%; height: 180px; }}
    .filters {{ flex-direction: column; }}
  }}
</style>
</head>
<body>

<div class="header">
  <h1>Car Finder</h1>
  <p>{len(listings)} listings found &middot; {date_str}</p>
</div>

<div class="filters">
  <div class="filter-group">
    <label>Max Price</label>
    <div style="display:flex; align-items:center; gap:8px;">
      <input type="range" id="priceFilter" min="0" max="10000" step="500" value="10000">
      <span class="range-value" id="priceValue">$10,000</span>
    </div>
  </div>
  <div class="filter-group">
    <label>Max Mileage</label>
    <div style="display:flex; align-items:center; gap:8px;">
      <input type="range" id="mileageFilter" min="0" max="180000" step="10000" value="180000">
      <span class="range-value" id="mileageValue">180,000 mi</span>
    </div>
  </div>
  <div class="filter-group">
    <label>Source</label>
    <select id="sourceFilter">
      <option value="all">All Sources</option>
    </select>
  </div>
  <div class="filter-group">
    <label>Make</label>
    <select id="makeFilter">
      <option value="all">All Makes</option>
      <option value="Toyota">Toyota</option>
      <option value="Honda">Honda</option>
    </select>
  </div>
  <div class="filter-group">
    <label>Sort By</label>
    <div style="display:flex; gap:4px;">
      <button class="sort-btn active" data-sort="price">Price</button>
      <button class="sort-btn" data-sort="mileage">Mileage</button>
      <button class="sort-btn" data-sort="year">Year</button>
    </div>
  </div>
</div>

<div class="stats" id="stats"></div>

<div class="listings" id="listings"></div>
<div class="no-results hidden" id="noResults">No listings match your filters.</div>

<script>
const listings = {listings_json};
let currentSort = 'price';
let sortAsc = true;

// Populate source filter
const sources = [...new Set(listings.map(l => l.source))].sort();
const sourceSelect = document.getElementById('sourceFilter');
sources.forEach(s => {{
  const opt = document.createElement('option');
  opt.value = s;
  opt.textContent = s.charAt(0).toUpperCase() + s.slice(1);
  sourceSelect.appendChild(opt);
}});

function formatPrice(p) {{ return p > 0 ? '$' + p.toLocaleString() : 'N/A'; }}
function formatMileage(m) {{ return m > 0 ? m.toLocaleString() + ' mi' : 'N/A'; }}

function renderListings() {{
  const maxPrice = parseInt(document.getElementById('priceFilter').value);
  const maxMileage = parseInt(document.getElementById('mileageFilter').value);
  const source = document.getElementById('sourceFilter').value;
  const make = document.getElementById('makeFilter').value;

  document.getElementById('priceValue').textContent = formatPrice(maxPrice);
  document.getElementById('mileageValue').textContent = maxMileage.toLocaleString() + ' mi';

  let filtered = listings.filter(l => {{
    if (l.price > maxPrice) return false;
    if (l.mileage > 0 && l.mileage > maxMileage) return false;
    if (source !== 'all' && l.source !== source) return false;
    if (make !== 'all' && l.make !== make) return false;
    return true;
  }});

  filtered.sort((a, b) => {{
    let va = a[currentSort] || 0;
    let vb = b[currentSort] || 0;
    if (currentSort === 'year') return sortAsc ? vb - va : va - vb;
    return sortAsc ? va - vb : vb - va;
  }});

  const container = document.getElementById('listings');
  const noResults = document.getElementById('noResults');
  document.getElementById('stats').innerHTML = 'Showing <span>' + filtered.length + '</span> of ' + listings.length + ' listings';

  if (filtered.length === 0) {{
    container.innerHTML = '';
    noResults.classList.remove('hidden');
    return;
  }}
  noResults.classList.add('hidden');

  container.innerHTML = filtered.map(l => {{
    const imgHtml = l.image_url
      ? '<img class="card-img" src="' + l.image_url + '" alt="' + l.title + '" loading="lazy">'
      : '<div class="card-img" style="display:flex;align-items:center;justify-content:center;color:#aaa;font-size:12px;">No Image</div>';
    return '<div class="card">'
      + imgHtml
      + '<div class="card-body">'
      + '<span class="card-source">' + l.source + '</span>'
      + '<h3 class="card-title"><a href="' + l.url + '" target="_blank">' + l.title + '</a></h3>'
      + '<div class="card-details">'
      + '<span class="card-price">' + formatPrice(l.price) + '</span>'
      + '<span class="card-mileage">' + formatMileage(l.mileage) + '</span>'
      + '<span class="card-location">📍 ' + l.location + '</span>'
      + '</div></div></div>';
  }}).join('');
}}

// Event listeners
document.getElementById('priceFilter').addEventListener('input', renderListings);
document.getElementById('mileageFilter').addEventListener('input', renderListings);
document.getElementById('sourceFilter').addEventListener('change', renderListings);
document.getElementById('makeFilter').addEventListener('change', renderListings);

document.querySelectorAll('.sort-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    const newSort = btn.dataset.sort;
    if (currentSort === newSort) {{ sortAsc = !sortAsc; }}
    else {{ currentSort = newSort; sortAsc = true; }}
    document.querySelectorAll('.sort-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    renderListings();
  }});
}});

renderListings();
</script>
</body>
</html>"""


def render_email_text(listings: list[Listing], date_str: str) -> str:
    listings_text = "\n".join(render_listing_text(l) for l in listings)
    return f"""Car Finder: {len(listings)} New Listings Found ({date_str})
==================================================

{listings_text}

---
Search: Toyota & Honda | Under $10,000 | Under 180,000 mi | Utah only
"""
