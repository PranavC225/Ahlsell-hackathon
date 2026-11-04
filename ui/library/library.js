/* Blueprint library for Ask. The sample furniture plan has a hand-made layout (the scripted backup
   for the "render a blueprint" mock-up): metres, origin at the room's top-left inner corner,
   x to the right, z down the plan. Item `key` links to products (see ROOM_ITEMS in glassmap/build_ui.py). */
window.GLASS_LIBRARY = {
  samples: [{
    id: 'sample-living-room',
    name: 'Sample living room',
    kind: 'Furniture plan',
    pdf: 'library/sample-living-room.pdf',
    thumb: 'library/sample-living-room-thumb.jpg',
    layout: {
      source: 'scripted',
      room: { width: 4.8, depth: 4.72, height: 2.5 },
      doors: [
        { wall: 'top', from: 0.25, to: 1.0, label: 'Door' },
        { wall: 'right', from: 0.55, to: 1.25, label: 'Door' },
      ],
      windows: [{ wall: 'left', from: 3.4, to: 4.5 }],
      items: [
        { type: 'fireplace', label: 'Fireplace', x: 1.87, z: 0, w: 1.05, d: 0.4 },
        { type: 'art', key: 'picture_hook', label: 'Art (above the fireplace)', wall: 'top', at: 2.4, y: 1.6, w: 0.9, h: 0.55 },
        { type: 'art', key: 'picture_hook', label: 'Art', wall: 'right', at: 2.5, y: 1.5, w: 0.7, h: 0.9 },
        { type: 'mirror', key: 'mirror', label: 'Mirror', wall: 'bottom', at: 1.18, y: 1.4, w: 0.55, h: 0.8 },
        { type: 'media_console', key: 'media_console', label: 'Bookcase / media console', x: 0, z: 1.3, w: 0.42, d: 1.85 },
        { type: 'rug', key: 'rug', label: 'Rug', x: 1.22, z: 0.7, w: 2.4, d: 3.45 },
        { type: 'armchair', key: 'armchair', label: 'Armchair', x: 1.5, z: 0.63, w: 0.62, d: 0.57, facing: 'down' },
        { type: 'armchair', key: 'armchair', label: 'Armchair', x: 2.72, z: 0.63, w: 0.62, d: 0.57, facing: 'down' },
        { type: 'side_table', key: 'side_table', label: 'Side table', cx: 2.4, cz: 0.82, r: 0.2 },
        { type: 'sofa', key: 'sofa', label: 'Sofa', x: 3.27, z: 1.45, w: 0.7, d: 1.9, facing: 'left' },
        { type: 'coffee_table', key: 'coffee_table', label: 'Coffee table', x: 2.02, z: 1.75, w: 0.9, d: 1.3 },
        { type: 'pouf', key: 'pouf', label: 'Pouf', x: 1.12, z: 1.83, w: 0.45, d: 0.4 },
        { type: 'pouf', key: 'pouf', label: 'Pouf', x: 1.12, z: 2.5, w: 0.45, d: 0.4 },
        { type: 'bench', key: 'bench', label: 'Bench', x: 1.72, z: 3.6, w: 1.4, d: 0.55 },
        { type: 'floor_lamp', key: 'floor_lamp', label: 'Floor lamp', cx: 3.7, cz: 1.15, r: 0.17 },
        { type: 'side_table', key: 'side_table', label: 'Side table', x: 3.42, z: 3.43, w: 0.4, d: 0.4, square: true },
        { type: 'table_lamp', key: 'table_lamp', label: 'Table lamp', cx: 3.62, cz: 3.63, r: 0.12 },
      ],
    },
  }],
};
