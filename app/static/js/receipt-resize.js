// Keep phone photos within the Worker memory budget. The server validates every upload.
const input = document.getElementById('receipt');
const form = input.form;
const submit = form.querySelector('button[type="submit"]');

form.addEventListener('submit', async event => {
  const file = input.files[0];
  if (!file || !window.createImageBitmap || !window.DataTransfer) return;
  event.preventDefault();
  if (submit.disabled) return;
  submit.disabled = true;
  let photo;
  try {
    photo = await createImageBitmap(file);
    const scale = Math.min(1, 1800 / Math.max(photo.width, photo.height),
      Math.sqrt(2000000 / (photo.width * photo.height)));
    if (scale < 1 || file.size > 2 * 1024 * 1024) {
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.floor(photo.width * scale));
      canvas.height = Math.max(1, Math.floor(photo.height * scale));
      canvas.getContext('2d').drawImage(photo, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.85));
      if (!blob) throw new Error();
      const files = new DataTransfer();
      files.items.add(new File([blob], 'beleg.jpg', { type: 'image/jpeg' }));
      input.files = files.files;
    }
    form.submit();
  } catch {
    input.setCustomValidity('Bitte wähle ein lesbares Foto als JPG, PNG oder WebP.');
    input.reportValidity();
    input.addEventListener('change', () => input.setCustomValidity(''), { once: true });
  } finally {
    photo?.close();
    submit.disabled = false;
  }
});
