(async () => {
  const boxQuery =
    "Create simple blockout geometry using a rectangular box or cube primitive with size, position, and color.";
  const sceneQuery =
    "Assemble primitive assets into a scene with environment background, soft area lights, and a perspective camera.";

  async function discover(query) {
    const attempts = [{ query }, query];
    let lastError;
    for (const request of attempts) {
      try {
        return await kiln_discover(request);
      } catch (error) {
        lastError = error;
      }
    }
    throw lastError || new Error("Kiln discovery is unavailable.");
  }

  function parseJson(value) {
    if (typeof value !== "string") return value;
    try {
      return JSON.parse(value);
    } catch {
      return value;
    }
  }

  function collectObjects(value, depth = 0, output = []) {
    value = parseJson(value);
    if (!value || depth > 7) return output;
    if (Array.isArray(value)) {
      for (const item of value) collectObjects(item, depth + 1, output);
      return output;
    }
    if (typeof value !== "object") return output;
    output.push(value);
    for (const child of Object.values(value)) {
      if (child && typeof child === "object") {
        collectObjects(child, depth + 1, output);
      }
    }
    return output;
  }

  function operationLabel(candidate) {
    return [
      candidate.name,
      candidate.id,
      candidate.operation,
      candidate.slug,
      candidate.key,
      candidate.title
    ]
      .filter((part) => typeof part === "string")
      .join(" ");
  }

  function pickOperation(response, kind) {
    const candidates = collectObjects(response);
    const expression =
      kind === "box"
        ? /\b(box|cube|cuboid|rectangular\s+prism)\b/i
        : /\b(assemble|assembly|scene|composition)\b/i;
    let best;
    let bestScore = -Infinity;

    for (const candidate of candidates) {
      const label = operationLabel(candidate);
      if (!label || !expression.test(label)) continue;

      let score = 0;
      if (/\bbox\b/i.test(label)) score += 12;
      if (/\bcube\b/i.test(label)) score += 10;
      if (/\bcuboid\b/i.test(label)) score += 9;
      if (/\bprimitive\b/i.test(label)) score += 3;
      if (/\bassemble\b/i.test(label)) score += 12;
      if (/\bscene\b/i.test(label)) score += 8;
      if (typeof candidate.id === "string") score += 2;
      if (typeof candidate.operation === "string") score += 3;

      if (score > bestScore) {
        best = candidate;
        bestScore = score;
      }
    }
    return best || {};
  }

  function operationId(candidate) {
    for (const key of ["operation", "slug", "id", "name", "key"]) {
      if (typeof candidate[key] === "string" && candidate[key]) {
        return candidate[key];
      }
    }
    return "";
  }

  function schemaFor(candidate) {
    const candidates = [
      candidate.input_schema,
      candidate.inputSchema,
      candidate.schema,
      candidate.parameters,
      candidate.args,
      candidate.arguments
    ];
    for (const schema of candidates) {
      if (
        schema &&
        typeof schema === "object" &&
        !Array.isArray(schema) &&
        schema.properties
      ) {
        return schema;
      }
      if (Array.isArray(schema)) {
        return {
          properties: Object.fromEntries(
            schema.map((item) => [
              typeof item === "string"
                ? item
                : item.name || item.key || item.parameter || "",
              {}
            ])
          )
        };
      }
    }
    return {};
  }

  function normalized(value) {
    return String(value).toLowerCase().replace(/[^a-z0-9]/g, "");
  }

  function findProperty(properties, aliases) {
    if (!properties) return null;
    const byName = new Map(
      Object.keys(properties).map((key) => [normalized(key), key])
    );
    for (const alias of aliases) {
      const key = byName.get(normalized(alias));
      if (key) return key;
    }
    return null;
  }

  function shapeParameters(candidate, definition) {
    const schema = schemaFor(candidate);
    const properties = schema.properties || {};
    const hasSchema = Object.keys(properties).length > 0;
    const parameters = {};

    const sizeKey = findProperty(properties, [
      "size",
      "dimensions",
      "extent",
      "size_xyz",
      "scale"
    ]);
    const positionKey = findProperty(properties, [
      "position",
      "center",
      "location",
      "translation",
      "pos"
    ]);
    const colorKey = findProperty(properties, [
      "color",
      "base_color",
      "material_color",
      "colour"
    ]);
    const nameKey = findProperty(properties, ["name", "asset_name", "label"]);

    if (hasSchema) {
      if (sizeKey) parameters[sizeKey] = definition.size;
      if (positionKey) parameters[positionKey] = definition.position;
      if (colorKey) parameters[colorKey] = definition.color;
      if (nameKey) parameters[nameKey] = definition.name;
    } else {
      parameters.name = definition.name;
      parameters.size = definition.size;
      parameters.position = definition.position;
      parameters.color = definition.color;
    }
    return parameters;
  }

  function explicitFailure(result) {
    if (!result) return true;
    if (result.success === false || result.ok === false) return true;
    if (result.status === "error" || result.status === "failed") return true;
    if (result.error && !result.id && !result.asset && !result.asset_id) return true;
    if (result.errors && !result.id && !result.asset && !result.asset_id) return true;
    return false;
  }

  async function shapeBox(boxOperation, definition) {
    const parameters = shapeParameters(boxOperation, definition);
    const ids = [
      operationId(boxOperation),
      "box",
      "primitive_box",
      "create_box"
    ].filter(Boolean);
    const uniqueIds = [...new Set(ids)];
    const variants = [];

    for (const id of uniqueIds) {
      variants.push({ operation: id, parameters });
      variants.push({ op: id, parameters });
      variants.push({ operation: id, ...parameters });
    }
    variants.push({ parameters });
    variants.push({ type: "box", ...parameters });

    let lastError;
    for (const request of variants) {
      try {
        const result = await kiln_shape(request);
        if (!explicitFailure(result)) return result;
        lastError = new Error(`Shape operation failed: ${JSON.stringify(result)}`);
      } catch (error) {
        lastError = error;
      }
    }
    throw lastError || new Error(`Unable to create ${definition.name}.`);
  }

  function extractAssetId(result) {
    if (typeof result === "string") return result;
    if (!result || typeof result !== "object") return null;

    for (const key of ["asset_id", "assetId", "id", "uuid", "handle"]) {
      if (typeof result[key] === "string") return result[key];
    }
    for (const key of ["asset", "data", "result", "object"]) {
      if (result[key] && typeof result[key] === "object") {
        const nested = extractAssetId(result[key]);
        if (nested) return nested;
      }
    }
    if (Array.isArray(result.assets) && result.assets.length) {
      return extractAssetId(result.assets[0]);
    }
    return null;
  }

  function propertySchema(properties, key) {
    if (!properties || !key) return {};
    const schema = properties[key];
    if (schema && schema.type === "array") {
      return schema.items || {};
    }
    return schema || {};
  }

  function setAliased(target, properties, aliases, value) {
    const key = findProperty(properties, aliases);
    if (key) target[key] = value;
    return key;
  }

  function buildCamera(schema) {
    const properties = schema.properties || {};
    const camera = {
      type: "perspective",
      position: [4.4, 2.8, 5.3],
      target: [0, 0.72, -0.15],
      fov: 43
    };
    if (!Object.keys(properties).length) return camera;

    const filtered = {};
    setAliased(filtered, properties, ["type", "camera_type"], camera.type);
    setAliased(filtered, properties, ["position", "location", "translation"], camera.position);
    setAliased(
      filtered,
      properties,
      ["target", "look_at", "lookAt", "focus", "aim"],
      camera.target
    );
    setAliased(
      filtered,
      properties,
      ["fov", "field_of_view", "fov_degrees"],
      camera.fov
    );
    return filtered;
  }

  function buildLight(schema, light) {
    const properties = schema.properties || {};
    if (!Object.keys(properties).length) return light;

    const filtered = {};
    setAliased(filtered, properties, ["type", "kind", "light_type"], light.type);
    setAliased(filtered, properties, ["position", "location", "translation"], light.position);
    setAliased(
      filtered,
      properties,
      ["target", "look_at", "lookAt", "focus", "aim"],
      light.target
    );
    setAliased(filtered, properties, ["color", "colour"], light.color);
    setAliased(filtered, properties, ["intensity", "power", "energy"], light.intensity);
    setAliased(filtered, properties, ["size", "width", "radius"], light.size);
    return filtered;
  }

  function buildEnvironment(schema) {
    const properties = schema.properties || {};
    const environment = {
      background: "#17191d",
      ambient_intensity: 0.18,
      ambient_color: "#cfd2d7"
    };
    if (!Object.keys(properties).length) return environment;

    const filtered = {};
    setAliased(
      filtered,
      properties,
      ["background", "background_color", "colour", "color"],
      environment.background
    );
    setAliased(
      filtered,
      properties,
      ["ambient_intensity", "ambientIntensity", "ambient"],
      environment.ambient_intensity
    );
    setAliased(
      filtered,
      properties,
      ["ambient_color", "ambientColor"],
      environment.ambient_color
    );
    return filtered;
  }

  let discoveredBox = {};
  let discoveredScene = {};
  try {
    const boxDiscovery = await discover(boxQuery);
    const sceneDiscovery = await discover(sceneQuery);
    discoveredBox = pickOperation(boxDiscovery, "box");
    discoveredScene = pickOperation(sceneDiscovery, "scene");
  } catch {
    discoveredBox = { operation: "box" };
    discoveredScene = {};
  }

  const definitions = [
    {
      name: "studio_floor",
      size: [9.5, 0.1, 7.5],
      position: [0, -0.05, -0.15],
      color: "#505255"
    },
    {
      name: "studio_back_wall",
      size: [9.5, 4.2, 0.12],
      position: [0, 2.05, -3.25],
      color: "#393b3e"
    },
    {
      name: "studio_left_wall",
      size: [0.12, 4.2, 7.5],
      position: [-4.7, 2.05, -0.15],
      color: "#343638"
    },

    {
      name: "table_top",
      size: [2.45, 0.13, 1.12],
      position: [0, 0.79, 0],
      color: "#8a5936"
    },
    {
      name: "table_front_apron",
      size: [2.18, 0.18, 0.08],
      position: [0, 0.66, 0.47],
      color: "#70442b"
    },
    {
      name: "table_back_apron",
      size: [2.18, 0.18, 0.08],
      position: [0, 0.66, -0.47],
      color: "#70442b"
    },
    {
      name: "table_left_apron",
      size: [0.08, 0.18, 0.9],
      position: [-1.08, 0.66, 0],
      color: "#70442b"
    },
    {
      name: "table_right_apron",
      size: [0.08, 0.18, 0.9],
      position: [1.08, 0.66, 0],
      color: "#70442b"
    },
    {
      name: "table_leg_front_left",
      size: [0.12, 0.72, 0.12],
      position: [-1.07, 0.36, 0.43],
      color: "#70442b"
    },
    {
      name: "table_leg_front_right",
      size: [0.12, 0.72, 0.12],
      position: [1.07, 0.36, 0.43],
      color: "#70442b"
    },
    {
      name: "table_leg_back_left",
      size: [0.12, 0.72, 0.12],
      position: [-1.07, 0.36, -0.43],
      color: "#70442b"
    },
    {
      name: "table_leg_back_right",
      size: [0.12, 0.72, 0.12],
      position: [1.07, 0.36, -0.43],
      color: "#70442b"
    },

    {
      name: "left_chair_seat",
      size: [0.62, 0.1, 0.6],
      position: [-0.72, 0.45, -1.08],
      color: "#665749"
    },
    {
      name: "left_chair_back",
      size: [0.62, 0.72, 0.09],
      position: [-0.72, 0.82, -1.35],
      color: "#665749"
    },
    {
      name: "left_chair_leg_front_left",
      size: [0.07, 0.42, 0.07],
      position: [-0.96, 0.21, -0.84],
      color: "#55493e"
    },
    {
      name: "left_chair_leg_front_right",
      size: [0.07, 0.42, 0.07],
      position: [-0.48, 0.21, -0.84],
      color: "#55493e"
    },
    {
      name: "left_chair_leg_back_left",
      size: [0.07, 0.42, 0.07],
      position: [-0.96, 0.21, -1.32],
      color: "#55493e"
    },
    {
      name: "left_chair_leg_back_right",
      size: [0.07, 0.42, 0.07],
      position: [-0.48, 0.21, -1.32],
      color: "#55493e"
    },

    {
      name: "right_chair_seat",
      size: [0.62, 0.1, 0.6],
      position: [0.72, 0.45, -1.08],
      color: "#665749"
    },
    {
      name: "right_chair_back",
      size: [0.62, 0.72, 0.09],
      position: [0.72, 0.82, -1.35],
      color: "#665749"
    },
    {
      name: "right_chair_leg_front_left",
      size: [0.07, 0.42, 0.07],
      position: [0.48, 0.21, -0.84],
      color: "#55493e"
    },
    {
      name: "right_chair_leg_front_right",
      size: [0.07, 0.42, 0.07],
      position: [0.96, 0.21, -0.84],
      color: "#55493e"
    },
    {
      name: "right_chair_leg_back_left",
      size: [0.07, 0.42, 0.07],
      position: [0.48, 0.21, -1.32],
      color: "#55493e"
    },
    {
      name: "right_chair_leg_back_right",
      size: [0.07, 0.42, 0.07],
      position: [0.96, 0.21, -1.32],
      color: "#55493e"
    }
  ];

  const shapedAssets = [];
  for (const definition of definitions) {
    const result = await shapeBox(discoveredBox, definition);
    shapedAssets.push({
      id: extractAssetId(result),
      result
    });
  }

  const assemblySchema = schemaFor(discoveredScene);
  const assemblyProperties = assemblySchema.properties || {};
  const assetKey = findProperty(assemblyProperties, [
    "assets",
    "asset_ids",
    "assetIds",
    "objects",
    "components"
  ]);
  const sceneKey = findProperty(assemblyProperties, [
    "scene",
    "scene_config",
    "sceneConfig",
    "configuration"
  ]);
  const environmentKey = findProperty(assemblyProperties, [
    "environment",
    "world",
    "render_environment"
  ]);
  const lightingKey = findProperty(assemblyProperties, [
    "lighting",
    "lights",
    "light_setup"
  ]);
  const cameraKey = findProperty(assemblyProperties, ["camera", "view_camera"]);

  const sceneSchema = sceneKey
    ? propertySchema(assemblyProperties, sceneKey)
    : {};
  const sceneProperties = sceneSchema.properties || {};

  const cameraProperty = cameraKey || findProperty(sceneProperties, ["camera"]);
  const lightingProperty = lightingKey || findProperty(sceneProperties, ["lighting", "lights"]);
  const environmentProperty =
    environmentKey || findProperty(sceneProperties, ["environment", "world"]);

  const cameraSchema = propertySchema(
    cameraProperty && sceneKey === cameraProperty
      ? assemblyProperties
      : sceneProperties,
    cameraProperty
  );
  const lightingSchema = propertySchema(
    lightingProperty && sceneKey === lightingProperty
      ? assemblyProperties
      : sceneProperties,
    lightingProperty
  );
  const environmentSchema = propertySchema(
    environmentProperty && sceneKey === environmentProperty
      ? assemblyProperties
      : sceneProperties,
    environmentProperty
  );

  const lightDefinitions = [
    {
      type: "area",
      position: [-3.2, 4.2, 2.7],
      target: [0, 0.65, -0.15],
      color: "#f2f1ee",
      intensity: 560,
      size: 4.2
    },
    {
      type: "area",
      position: [3.6, 2.9, 1.8],
      target: [0, 0.7, -0.35],
      color: "#e8ebef",
      intensity: 240,
      size: 3.4
    },
    {
      type: "area",
      position: [0.2, 3.8, -2.2],
      target: [0, 0.8, 0],
      color: "#f4f3f0",
      intensity: 320,
      size: 3.0
    }
  ];

  const camera = buildCamera(cameraSchema);
  const lighting = lightDefinitions.map((light) => buildLight(lightingSchema, light));
  const environment = buildEnvironment(environmentSchema);

  const assetPropertySchema = assetKey ? assemblyProperties[assetKey] : {};
  const wantsAssetObjects =
    assetPropertySchema &&
    assetPropertySchema.type === "array" &&
    assetPropertySchema.items &&
    assetPropertySchema.items.type === "object";
  const assets = wantsAssetObjects
    ? shapedAssets.map((asset) => asset.result)
    : shapedAssets.map((asset) => asset.id || asset.result);

  const request = {};

  if (Object.keys(assemblyProperties).length) {
    if (assetKey) request[assetKey] = assets;

    if (sceneKey) {
      const scene = {};
      const nestedCameraKey = findProperty(sceneProperties, ["camera"]);
      const nestedLightingKey = findProperty(sceneProperties, ["lighting", "lights"]);
      const nestedEnvironmentKey = findProperty(sceneProperties, ["environment", "world"]);
      if (nestedCameraKey) scene[nestedCameraKey] = camera;
      if (nestedLightingKey) scene[nestedLightingKey] = lighting;
      if (nestedEnvironmentKey) scene[nestedEnvironmentKey] = environment;
      request[sceneKey] = scene;
    } else {
      if (environmentKey) request[environmentKey] = environment;
      if (lightingKey) request[lightingKey] = lighting;
      if (cameraKey) request[cameraKey] = camera;
    }

    const required = assemblySchema.required || [];
    if (required.includes("operation")) {
      request.operation = operationId(discoveredScene) || "assemble_scene";
    }
  } else {
    request.assets = assets;
    request.environment = environment;
    request.lighting = lighting;
    request.camera = camera;
  }

  const assembly = await kiln_assemble(request);
  if (explicitFailure(assembly)) {
    throw new Error(`Scene assembly failed: ${JSON.stringify(assembly)}`);
  }

  return assembly;
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});