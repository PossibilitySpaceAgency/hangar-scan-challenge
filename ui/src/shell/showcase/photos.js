// Vendor product photos for the showcase (project lead 12/18 13:55 PT: "get product photos into each showcase").
// Hotlinked from the vendor's own page or press release, never copied into the repo: rights are not
// cleared for redistribution. `terms` says what the source states. Each figure credits and links its page.
// URLs found 12/18 from each page's og:image or gallery; a dead link hides its figure.
export const PHOTOS = {
  'boston-dynamics-spot': [{
    src: 'https://bostondynamics.com/wp-content/uploads/2023/05/spot_above_dock-web-2.jpg',
    alt: 'Spot standing over its dock', credit: 'Boston Dynamics',
    page: 'https://bostondynamics.com/news/boston-dynamics-expands-spot-product-line/', terms: 'Press release image; no licence stated',
  }],
  'riegl-vz-600i': [{
    src: 'https://www.riegl.com/fileadmin/media/Products/01_Terrestrial_Scanning/RIEGL_VZ-600i/Gallery/VZ-600i_4x3_Gallery_2025-06_11.jpg',
    alt: 'RIEGL VZ-600i terrestrial laser scanner', credit: 'RIEGL',
    page: 'https://www.riegl.com/VZ-600i/', terms: 'Product page gallery; no licence stated',
  }],
  'ascent-spirit': [{
    src: 'https://ml.globenewswire.com/Resource/Download/9c7a207a-95b9-454f-a881-b129771fddf5?size=3',
    alt: 'Ascent AeroSystems Spirit coaxial UAV', credit: 'Ascent AeroSystems via GlobeNewswire',
    page: 'https://www.globenewswire.com/NewsRoom/AttachmentNg/9c7a207a-95b9-454f-a881-b129771fddf5/en', terms: 'Press release attachment; no licence stated',
  }],
  'photoneo-motioncam3d-l': [{
    src: 'https://www.photoneo.com/wp-content/uploads/2020/11/L1-PNG1-1.png',
    alt: 'Photoneo MotionCam-3D L', credit: 'Photoneo',
    page: 'https://photoneo.com/products/motioncam-3d-l', terms: 'Product page image; no licence stated',
  }],
  'axis-q1809-le': [{
    src: 'https://www.axis.com/sites/axis/files/styles/standard_1360_x_auto/public/2025-09/q1809le_ceiling_front_2508_Productimagewithcropping.png.webp?itok=TR-wfrHf',
    alt: 'AXIS Q1809-LE bullet camera', credit: 'Axis Communications',
    page: 'https://www.axis.com/en-gb/products/axis-q1809-le', terms: 'Product page image; no licence stated',
  }],
  'lucid-trt245s-mc': [{
    src: 'https://thinklucid.com/wp-content/uploads/2022/10/Triton2-IP67-Dust-Water-Camera.jpg',
    alt: 'LUCID Triton2 camera in its IP67 lens tube', credit: 'LUCID Vision Labs',
    page: 'https://thinklucid.com/triton2-gige-machine-vision/', terms: 'Product family page image (Triton2 IP67, not the exact 24.5 MP model); no licence stated',
  }],
};

const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const fig = p => `<figure class="sc-photo"><a href="${esc(p.page)}" target="_blank" rel="noopener noreferrer"><img src="${esc(p.src)}" alt="${esc(p.alt)}" loading="lazy" referrerpolicy="no-referrer" onerror="this.closest('figure').remove()"></a>`
  + `<figcaption>${esc(p.alt)} · <a href="${esc(p.page)}" target="_blank" rel="noopener noreferrer" data-hint="${esc(p.terms)}">© ${esc(p.credit)} ↗</a></figcaption></figure>`;

// A strip of the photos for these catalogue ids, in order; empty when none are known.
export function photos(ids) {
  const list = ids.flatMap(id => PHOTOS[id] ?? []);
  return list.length ? `<div class="sc-photos">${list.map(fig).join('')}</div>` : '';
}
