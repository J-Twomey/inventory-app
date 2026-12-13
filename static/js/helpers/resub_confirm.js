// The server refuses to remove a RESUB item's grade unless this query param is sent
export function confirmResubGradeRemoval(form, action) {
  const message =
    `This item has an intent of RESUB. ${action} will remove its grade, ` +
    'and its intent will be changed to TBD.\n\nContinue?';
  if (!window.confirm(message)) return false;

  const url = new URL(form.action);
  url.searchParams.set('confirm_resub_removal', 'true');
  form.action = url.toString();
  return true;
}
