
function build() {
  const root = createRoot("RainNightStreet");
  const roadMat = gameMaterial(0x23262b);
  const kerbMat = gameMaterial(0x4b5058);
  const poleMat = gameMaterial(0x33383f);
  const lampMat = gameMaterial(0xfff0c4);
  const unit = boxGeo(1, 1, 1);

  createPart("Road", unit, roadMat, { position: [0, 0.02, 0], scale: [16, 0.04, 6], parent: root });
  createPart("KerbLeft", unit, kerbMat, { position: [-4.2, 0.1, 0], scale: [0.4, 0.2, 6], parent: root });
  createPart("KerbRight", unit, kerbMat, { position: [4.2, 0.1, 0], scale: [0.4, 0.2, 6], parent: root });
  createPart("LampPole", unit, poleMat, { position: [-2.6, 1.8, -1.4], scale: [0.12, 3.6, 0.12], parent: root });
  createPart("LampHead", unit, lampMat, { position: [-2.6, 3.62, -1.4], scale: [0.5, 0.18, 0.3], parent: root });
  createPart("Mailbox", unit, kerbMat, { position: [2.4, 0.55, 1.2], scale: [0.7, 1.1, 0.5], parent: root });
  createPart("Parcel", unit, poleMat, { position: [1.2, 0.2, 2.0], scale: [0.4, 0.4, 0.3], parent: root });
  return root;
}
