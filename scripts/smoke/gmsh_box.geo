SetFactory("OpenCASCADE");

// 30 mm x 20 mm x 40 mm rectangular cavity used by the environment smoke test.
Box(1) = {0, 0, 0, 0.03, 0.02, 0.04};
Mesh.CharacteristicLengthMin = 0.005;
Mesh.CharacteristicLengthMax = 0.005;
Mesh.MshFileVersion = 2.2;
