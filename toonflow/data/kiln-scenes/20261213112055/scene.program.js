const meta = { name: 'Minimal Film Studio' };
function build() {
  const root = createRoot('MinimalFilmStudio');
  const floorMaterial = gameMaterial(0x303236);
  const backdropMaterial = gameMaterial(0x55575a);
  const woodMaterial = gameMaterial(0x8a6a4a);
  const darkWoodMaterial = gameMaterial(0x6f5038);
  createPart('StudioFloor', planeGeo(8, 8), floorMaterial, { position: [0, 0, 0], parent: root });
  createPart('Backdrop', boxGeo(0.08, 4, 6), backdropMaterial, { position: [0, 2, -3], parent: root });
  createPart('TableTop', boxGeo(0.8, 0.08, 1.6), woodMaterial, { position: [0, 0.76, 0], parent: root });
  createPart('TableLegA', boxGeo(0.08, 0.72, 0.08), darkWoodMaterial, { position: [-0.68, 0.36, -0.3], parent: root });
  createPart('TableLegB', boxGeo(0.08, 0.72, 0.08), darkWoodMaterial, { position: [0.68, 0.36, -0.3], parent: root });
  createPart('TableLegC', boxGeo(0.08, 0.72, 0.08), darkWoodMaterial, { position: [-0.68, 0.36, 0.3], parent: root });
  createPart('TableLegD', boxGeo(0.08, 0.72, 0.08), darkWoodMaterial, { position: [0.68, 0.36, 0.3], parent: root });
  createPart('LeftChairSeat', boxGeo(0.46, 0.06, 0.46), woodMaterial, { position: [-1.28, 0.46, 0], parent: root });
  createPart('LeftChairBack', boxGeo(0.06, 0.52, 0.46), woodMaterial, { position: [-1.49, 0.75, 0], parent: root });
  createPart('LeftChairLegA', boxGeo(0.06, 0.43, 0.06), darkWoodMaterial, { position: [-1.43, 0.215, -0.17], parent: root });
  createPart('LeftChairLegB', boxGeo(0.06, 0.43, 0.06), darkWoodMaterial, { position: [-1.43, 0.215, 0.17], parent: root });
  createPart('LeftChairLegC', boxGeo(0.06, 0.43, 0.06), darkWoodMaterial, { position: [-1.13, 0.215, -0.17], parent: root });
  createPart('LeftChairLegD', boxGeo(0.06, 0.43, 0.06), darkWoodMaterial, { position: [-1.13, 0.215, 0.17], parent: root });
  createPart('RightChairSeat', boxGeo(0.46, 0.06, 0.46), woodMaterial, { position: [1.28, 0.46, 0], parent: root });
  createPart('RightChairBack', boxGeo(0.06, 0.52, 0.46), woodMaterial, { position: [1.49, 0.75, 0], parent: root });
  createPart('RightChairLegA', boxGeo(0.06, 0.43, 0.06), darkWoodMaterial, { position: [1.13, 0.215, -0.17], parent: root });
  createPart('RightChairLegB', boxGeo(0.06, 0.43, 0.06), darkWoodMaterial, { position: [1.13, 0.215, 0.17], parent: root });
  createPart('RightChairLegC', boxGeo(0.06, 0.43, 0.06), darkWoodMaterial, { position: [1.43, 0.215, -0.17], parent: root });
  createPart('RightChairLegD', boxGeo(0.06, 0.43, 0.06), darkWoodMaterial, { position: [1.43, 0.215, 0.17], parent: root });
  return root;
}