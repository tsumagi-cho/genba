/* Local-only dew point estimate. No network or storage. */
(() => {
  const box = document.getElementById('dew-point-calculator');
  if (!box) return;
  const temp = box.querySelector('#dew-room-temp');
  const humidity = box.querySelector('#dew-room-humidity');
  const surface = box.querySelector('#dew-surface-temp');
  const result = box.querySelector('#dew-result');
  const button = box.querySelector('button');
  if (!temp || !humidity || !surface || !result || !button) return;
  button.addEventListener('click', () => {
    const t = temp.valueAsNumber, h = humidity.valueAsNumber, s = surface.valueAsNumber;
    if (!Number.isFinite(t) || !Number.isFinite(h) || t < 0 || t > 40 || h < 10 || h > 100 ||
        (surface.value !== '' && (!Number.isFinite(s) || s < 0 || s > 40))) {
      result.textContent = '室温・表面温度は0〜40℃、湿度は10〜100％の範囲で入力してください。';
      return;
    }
    const g = Math.log(h / 100) + 17.62 * t / (243.12 + t);
    const d = 243.12 * g / (17.62 - g);
    let message = '露点の概算：' + d.toFixed(1) + '℃。';
    if (Number.isFinite(s)) message += s <= d ? ' 入力した表面温度は露点以下です。結露が生じる可能性があります。' : ' 入力した表面温度は露点より高いですが、局所的な温度差や測定誤差には注意してください。';
    result.textContent = message + ' 診断や安全保証ではありません。';
  });
  button.disabled = false;
})();
