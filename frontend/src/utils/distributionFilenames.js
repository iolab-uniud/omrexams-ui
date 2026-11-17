export function getDistributionFileInfo(filename) {
  const leading = /^(\d+)-.+-consegna[1-9]\d*-A[34](?:-v[1-9]\d*)?\.pdf$/i.exec(filename);
  const legacy = /^.+-consegna[1-9]\d*-A[34]-(\d+)(?:-\d+)?\.pdf$/i.exec(filename);
  const match = leading || legacy;
  return {
    isDistribution: Boolean(match),
    isFirstDistribution: Boolean(match && Number(match[1]) === 1)
  };
}
