// 一次性：從 react-icons（Tabler，MIT 授權）抽出用到的圖示成 icons.json，讓 render.js 不需任何圖示套件
const G = "/opt/npm-tools/node_modules/";
const R = require(G + "react"), S = require(G + "react-dom/server");
const tb = require(G + "react-icons/tb"), pi = require(G + "react-icons/pi");
const want = {
  sat: tb.TbSatellite, antenna: tb.TbAntenna, tower: tb.TbBuildingBroadcastTower, towerOff: tb.TbTowerOff,
  drone: tb.TbDrone, radar: tb.TbRadar2, phone: tb.TbDeviceMobile, phoneOff: tb.TbDeviceMobileOff,
  router: tb.TbRouter, shield: tb.TbShieldCheck, lock: tb.TbLock, key: tb.TbKey, cert: tb.TbCertificate,
  storm: tb.TbCloudStorm, rain: tb.TbCloudRain, wind: tb.TbWind, truck: tb.TbTruck, bank: tb.TbBuildingBank,
  hospital: tb.TbBuildingHospital, users: tb.TbUsers, user: tb.TbUser, finger: tb.TbFingerprint, coins: tb.TbCoins,
  gavel: tb.TbGavel, scale: tb.TbScale, link: tb.TbLink, cube: tb.TbCube, cubes: tb.TbBox, clock: tb.TbClock,
  msg: tb.TbMessage2, eye: tb.TbEye, eyeOff: tb.TbEyeOff, bolt: tb.TbBolt, boltOff: tb.TbBoltOff, road: tb.TbRoad,
  alert: tb.TbAlertTriangle, exchange: tb.TbArrowsExchange, route: tb.TbRoute, packet: tb.TbPackage,
  check: tb.TbCircleCheck, x: tb.TbCircleX, wifiOff: tb.TbWifiOff, wave: tb.TbWaveSine, map: tb.TbMapPin,
  chart: tb.TbChartLine, file: tb.TbFileText, db: tb.TbDatabase, code: tb.TbCode, cpu: tb.TbCpu,
  building: tb.TbBuildingCommunity, govt: tb.TbBuildingBank, flag: tb.TbFlag, hourglass: tb.TbHourglass,
  hurricane: pi.PiHurricane, celltower: pi.PiCellTower, world: tb.TbWorld, gauge: tb.TbGauge, sms: tb.TbMessageCircle,
  search: tb.TbZoomCheck, box: tb.TbBox, chain: tb.TbLink, ban: tb.TbBan, heart: tb.TbHeartHandshake, mask: tb.TbMask,
  arrowsSplit: tb.TbArrowsSplit, sliders: tb.TbAdjustmentsHorizontal, calendar: tb.TbCalendar, receipt: tb.TbReceipt,
};
const out = {};
for (const [k, C] of Object.entries(want)) {
  if (!C) { console.error("缺圖示", k); continue; }
  const svg = S.renderToStaticMarkup(R.createElement(C, { size: "1em" }));
  out[k] = svg.replace(/^<svg[^>]*>/, "").replace(/<\/svg>$/, "");
  const vb = svg.match(/viewBox="([^"]+)"/)[1]; const sw = svg.match(/stroke-width="([^"]+)"/);
  out[k] = { vb, body: out[k], stroke: !!svg.match(/stroke="currentColor"/), sw: sw ? sw[1] : null };
}
require("fs").writeFileSync(__dirname + "/icons.json", JSON.stringify(out));
console.log(Object.keys(out).length, "icons");
