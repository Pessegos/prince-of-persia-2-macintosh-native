"""Original guard rendering, damage bursts and the game's health-bottle HUD."""

import struct
from dataclasses import replace

from PIL import Image, ImageOps

from pop2.animation_data import (
    character_collision_bounds, parse_aframe_records, parse_frame_records, shape_id_for_action,
)
from pop2.render_opening import (
    ROOM_ORIGIN_X, character_sprite_top, decode_ctbl, decode_shap,
)
from pop2.object_order import DrawObject, character_kind, object_drawing_x


def sword_palette_for_level(prince, level_kind):
    colors = decode_ctbl(prince['CTBL'][1000 + level_kind]['data'])
    palette = {239 + index: color for index, color in colors.items()}
    # A few sword SHAPs use index 250, absent from CTBL:1005.
    palette[250] = (150, 69, 0, 255)
    return palette


FLAME_SWORD_FILE = 'FlameSword.rsrc'


def opponent_artwork(level, sword_shapes, sword_base, sword_palette, artwork=None):
    """The level's ordinary opponent artwork, plus level twelve's flaming
    sword (opponent set 1, 3:5f58) when FlameSword.rsrc is imported."""
    from pop2.render_opening import load_resource_file

    default = GuardArtwork(load_resource_file(artwork or guard_artwork_file(level)),
                           sword_shapes, sword_base, sword_palette)
    flame = None
    if struct.unpack_from('>h', level.data, 0x21a4)[0] == 7:
        try:
            flame = FlameSwordArtwork(load_resource_file(FLAME_SWORD_FILE))
        except (FileNotFoundError, KeyError):
            flame = None
    clones = None
    if level.kind == 6:
        kid = load_resource_file('Kid.rsrc')
        clones = FinalCloneArtwork(
            kid, parse_frame_records(kid['FRAM'][25001]['data']),
            int.from_bytes(kid['SHPL'][25001]['data'][:2], 'big'),
            decode_ctbl(kid['CTBL'][25008]['data']), default)
    return OpponentArtwork(default, flame, clones)


def guard_artwork_file(level):
    """The ordinary opponents' file by LEVL opponent set (0x21a4; 3:5f58):
    the caverns' skeletons, the temple's birdheads (set 7), else guards."""
    if struct.unpack_from('>h', level.data, 0x21a4)[0] == 7:
        return 'Birdhead.rsrc'
    return 'Skeleton.rsrc' if level.kind == 3 else 'Guard.rsrc'


def actor_draw_object(state, bounds, item=None):
    """The character's entry in DrawObjs' object table (AddCharObj 3:0130).

    The bottom is the shape's (Y + frame dy, 3:0b4a); X is the drawing point,
    the mirrored shape's right edge or the plain one's left. The inert
    skeleton pile's FRAM offset adds ten to its bottom, so its bones cover
    the Prince's feet. pop2.object_order sorts these with the moving objects.
    """
    anchor = bounds[2] + 1 if state.facing else bounds[0]
    return DrawObject(anchor, bounds[3], character_kind(state.actor_type), state.action, item)


def slab_crush_draw_state(actor, previous_poses):
    """Keep the pre-impact expression during the head crush's first frame.

    SEQS146 really starts with resting pose150. Only its displayed pose is
    replaced; the native sequence cursor, motion and death timing stay intact.
    The scene discards these presentation snapshots at the next frame start.
    """
    state = actor.state
    previous = previous_poses.get(id(actor))
    if (previous is not None and previous[0] is actor and state.actor_type in (7, 8)
            and state.sequence_id == state.source_sequence_id == 146
            and state.cursor == 1 and state.action == 150):
        return replace(state, action=previous[1])
    return state


class GuardArtwork:
    def __init__(self, resource, sword_shapes, sword_base, sword_palette):
        self.shapes = resource["SHAP"]
        self.base = int.from_bytes(resource["SHPL"][750]["data"][:2], "big")
        self.frames = parse_frame_records(resource["FRAM"][750]["data"])
        self.attachments = parse_aframe_records(resource["AFRM"][750]["data"])
        # InitOpps generator +0x0c, then CODE:6 0x4210: CTBL = 749 + variant.
        self.palettes = {key - 749: decode_ctbl(value["data"])
                         for key, value in resource["CTBL"].items()}
        self.sword_shapes = sword_shapes
        self.sword_base = sword_base
        self.sword_palette = sword_palette
        self.cache = {}
        self.sword_cache = {}

    def record(self, state):
        from pop2.combat import actor_frame_index

        return self.frames[actor_frame_index(state)]

    def body(self, state, palette_variant=1):
        from pop2.combat import actor_frame_index

        index = actor_frame_index(state)
        shape_id = shape_id_for_action(self.frames, self.base, index)
        if shape_id is None:
            return None
        shapes, palette = self.shapes, self.palettes[palette_variant]
        if state.actor_type == 4 and 206 <= state.action <= 209:
            # SetupSword 3:0b76-0b98 switches bones to environment bank 4,
            # adding 109 to the FRAM shape index, not to the skeleton bank.
            from pop2.caverns import cavern_assets
            _, resources, palette, _ = cavern_assets()
            base = int.from_bytes(resources['SHPL'][3500]['data'][:2], 'big')
            shape_id = base + 109 + self.frames[index].shape_index
            shapes = resources['SHAP']
        key = (shape_id, palette_variant)
        if key not in self.cache:
            self.cache[key] = decode_shap(shapes[shape_id]['data'], palette)
        return self.cache[key]

    def draw(self, image, state, floor_y, palette_variant=1):
        from pop2.combat import actor_frame_index

        if state.actor_type == 4 and state.source_sequence_id == 115:
            return  # The lava pool draws the sinking skeleton, CODE:8 34a6.
        index = actor_frame_index(state)
        body = self.body(state, palette_variant)
        final_guard = state.level_kind == 6 and state.actor_type == 2
        if body is None and not final_guard:
            return
        record = self.frames[index]
        attachment = self.attachments[record.afrm_index]
        x = state.target_x + (record.offset_x if state.facing else -record.offset_x)
        bottom = floor_y + state.current_y + record.offset_y
        if body is not None:
            if state.facing:
                body = ImageOps.mirror(body)
            left = x - body.width if state.facing else x
            top = character_sprite_top(bottom, body.height)
            image.paste(body, (left, top), body)
            bounds = (left, top, left + body.width - 1, bottom)
        if final_guard and attachment[0] == 6:
            # 3:0a36 links the kind-9 object to its body. DrawObjs draws it
            # just after that body, even when the FRAM shape is absent.
            return self._draw_shimmer(image, state, palette_variant, x, bottom, attachment)
        if body is not None:
            return self.draw_sword(image, state, bounds, attachment)

    def _draw_shimmer(self, image, state, palette_variant, x, bottom, attachment):
        # 3:0dca: the AFRM shape comes from the same bank and palette as
        # the guard. The signed offsets are relative to its drawing point.
        _, shape_index, dx, dy = attachment
        shape_id = self.base + shape_index
        key = (shape_id, palette_variant)
        if key not in self.cache:
            self.cache[key] = decode_shap(self.shapes[shape_id]['data'],
                                          self.palettes[palette_variant])
        sprite = self.cache[key]
        if state.facing:
            sprite = ImageOps.mirror(sprite)
        left = x + dx - sprite.width if state.facing else x - dx
        bottom += dy
        top = character_sprite_top(bottom, sprite.height)
        image.paste(sprite, (left, top), sprite)
        return left, top, left + sprite.width - 1, bottom

    def draw_sword(self, image, state, body_bounds, attachment):
        kind, sword_index, dx, dy = attachment
        if kind != 1 or sword_index < 0:
            return
        sword_id = self.sword_base + sword_index
        if sword_id not in self.sword_cache:
            self.sword_cache[sword_id] = decode_shap(
                self.sword_shapes[sword_id]["data"], self.sword_palette)
        sword = self.sword_cache[sword_id]
        left, _top, right, bottom = body_bounds
        if state.facing:
            sword = ImageOps.mirror(sword)
            sword_x = right + 1 + dx - sword.width
        else:
            sword_x = left - dx
        sword_y = character_sprite_top(bottom + dy, sword.height)
        image.paste(sword, (sword_x, sword_y), sword)
        # The sword (attachment type 1) is its own object, 3:0e14-0e84; its
        # rectangle (inclusive, as `bounds`) marks cells for a front redraw too.
        return (sword_x, sword_y, sword_x + sword.width - 1, sword_y + sword.height - 1)

    def bounds(self, state, floor_y):
        from pop2.combat import actor_frame_index

        index = actor_frame_index(state)
        body = self.body(state)
        if body is None:
            return (state.target_x, floor_y, state.target_x, floor_y)
        record = self.frames[index]
        anchor = body.width - record.offset_x if state.facing else record.offset_x
        left = state.target_x - anchor
        bottom = floor_y + state.current_y + record.offset_y
        return (left, character_sprite_top(bottom, body.height),
                left + body.width - 1, bottom)

    def collision_bounds(self, state, floor_y, sword_drawn):
        from pop2.combat import actor_frame_index

        record = self.frames[actor_frame_index(state)]
        return character_collision_bounds(state, self.bounds(state, floor_y),
                                          self.attachments[record.afrm_index], sword_drawn)


class FinalCloneArtwork:
    """Jaffar's false Princes: actor 6 uses Kid frames and CTBL 25008."""

    def __init__(self, kid, frames, first_shape_id, palette, sword_art):
        self.shapes = kid['SHAP']
        self.frames = frames
        self.first_shape_id = first_shape_id
        self.palette = palette
        self.attachments = parse_aframe_records(kid['AFRM'][25001]['data'])
        self.sword_art = sword_art
        self.cache = {}
        self.burn_palette = {index - 223: color for index, color
                             in decode_ctbl(kid['CTBL'][4077]['data']).items()}
        self.burn_cache = {}

    def record(self, state):
        return self.frames[state.action]

    def body(self, state):
        shape_id = shape_id_for_action(self.frames, self.first_shape_id, state.action)
        if shape_id is None:
            return None
        if shape_id not in self.cache:
            self.cache[shape_id] = decode_shap(self.shapes[shape_id]['data'], self.palette)
        return self.cache[shape_id]

    def bounds(self, state, floor_y):
        body = self.body(state)
        if body is None:
            return (state.target_x, floor_y, state.target_x, floor_y)
        record = self.record(state)
        anchor = body.width - record.offset_x if state.facing else record.offset_x
        left = state.target_x - anchor
        bottom = floor_y + state.current_y + record.offset_y
        return (left, character_sprite_top(bottom, body.height),
                left + body.width - 1, bottom)

    def display_bounds(self, state, floor_y):
        left, top, right, bottom = self.bounds(state, floor_y)
        point = right + 1 if state.facing else left
        offset = object_drawing_x(point) - point
        return left + offset, top, right + offset, bottom

    def draw(self, image, state, floor_y, *, separate_sword=False):
        body = self.body(state)
        if body is None:
            return
        bounds = self.display_bounds(state, floor_y)
        if state.facing:
            body = ImageOps.mirror(body)
        image.paste(body, bounds[:2], body)
        # The opponent pass at 3:09e2-09f6 uses the current Kid AFRM
        # record and suppresses the sword in mode 5.
        attachment = self.attachments[self.record(state).afrm_index]
        if attachment[0] != 1 or attachment[1] < 0 or state.sequence_mode == 5:
            return
        layer = Image.new('RGBA', image.size) if separate_sword else image
        sword = self.sword_art.draw_sword(layer, state, bounds, attachment)
        return (layer, sword) if separate_sword else sword

    def burn_flame(self, state, bounds):
        """SetupOpponent 3:0a6e -> 10:2fbe puts the AFRM flame on top."""
        if not 306 <= state.action <= 318:
            return None
        record = self.record(state)
        _kind, piece, dx, dy = self.attachments[record.afrm_index]
        shape = 4092 + piece
        if shape not in self.shapes:
            return None
        if shape not in self.burn_cache:
            self.burn_cache[shape] = decode_shap(self.shapes[shape]['data'], self.burn_palette)
        sprite = self.burn_cache[shape]
        bottom = bounds[3]
        # Do not depend on the body's bounds. Poses 309 onward carry the
        # FRAM anchor and the AFRM offset even though the body has no shape.
        direction = 1 if state.facing else -1
        source_x = state.target_x + direction * (record.offset_x + dx)
        source_x -= int(source_x < 0)
        x = source_x
        if state.facing:
            x -= sprite.width
            sprite = ImageOps.mirror(sprite)
        y = character_sprite_top(bottom + dy, sprite.height)
        return sprite, x, y, source_x

    def collision_bounds(self, state, floor_y, sword_drawn):
        record = self.record(state)
        return character_collision_bounds(state, self.bounds(state, floor_y),
                                          self.attachments[record.afrm_index], sword_drawn)


class FlameSwordArtwork(GuardArtwork):
    """FlameSword.rsrc: no body, only the AFRM piece in its own SHAP bank
    (SetupSword 3:0b16-0b2a, image set 3) at AddFCharX of the piece's X."""

    def __init__(self, resource):
        self.shapes = resource["SHAP"]
        self.base = int.from_bytes(resource["SHPL"][750]["data"][:2], "big")
        self.frames = parse_frame_records(resource["FRAM"][750]["data"])
        self.attachments = parse_aframe_records(resource["AFRM"][750]["data"])
        self.palette = decode_ctbl(resource["CTBL"][750]["data"])
        self.cache = {}

    def body(self, state, palette_variant=1):
        return None

    def placement(self, state, floor_y, piece=None):
        from pop2.combat import actor_frame_index

        record = self.frames[actor_frame_index(state)]
        kind, shape, dx, dy = self.attachments[record.afrm_index]
        piece = shape if piece is None else piece
        if piece < 0 or kind != 1:
            return None
        if piece not in self.cache:
            image = decode_shap(self.shapes[self.base + piece]["data"], self.palette)
            self.cache[piece] = (image, ImageOps.mirror(image))
        image, mirrored = self.cache[piece]
        # Native X = X +/- (FRAM X + AFRM X), Y = Y + FRAM Y + AFRM Y, with
        # the same edge rule as an attached guard sword.
        offset = record.offset_x + dx
        bottom = floor_y + state.current_y + record.offset_y + dy
        if state.facing:
            return mirrored, state.target_x + offset - mirrored.width, bottom
        return image, state.target_x - offset, bottom

    def draw(self, image, state, floor_y, palette_variant=1, piece=None):
        placed = self.placement(state, floor_y, piece)
        if placed is None:
            return
        sprite, x, bottom = placed
        image.paste(sprite, (x, character_sprite_top(bottom, sprite.height)), sprite)

    def bounds(self, state, floor_y, piece=None):
        placed = self.placement(state, floor_y, piece)
        if placed is None:
            return (state.target_x, floor_y, state.target_x, floor_y)
        sprite, x, bottom = placed
        return (x, character_sprite_top(bottom, sprite.height), x + sprite.width - 1, bottom)

    def collision_bounds(self, state, floor_y, sword_drawn):
        return self.bounds(state, floor_y)


class OpponentArtwork:
    """The loaded opponent set (a5-0x46dc, CheckLoadedOppSet 3:5278). Frame
    records follow the set loaded for the Prince's room; each actor is drawn
    with its own file (the port does not reproduce mismatched side rooms)."""

    def __init__(self, default, flame=None, clones=None):
        self.default, self.flame = default, flame
        self.clones = clones
        self.current = default

    def select_room(self, actors):
        self.current = (self.flame if self.flame is not None
                        and any(actor.state.actor_type == 10 for actor in actors) else self.default)

    def _art(self, state):
        if state.actor_type == 6 and self.clones is not None:
            return self.clones
        return self.flame if state.actor_type == 10 and self.flame is not None else self.default

    def record(self, state):
        from pop2.combat import actor_frame_index

        art = self._art(state)
        return art.record(state) if art is self.clones else art.frames[actor_frame_index(state)]

    @property
    def frames(self):
        return self.current.frames

    @property
    def base(self):
        return self.current.base

    @property
    def attachments(self):
        return self.current.attachments

    def body(self, state, palette_variant=1):
        art = self._art(state)
        return art.body(state) if art is self.clones else art.body(state, palette_variant)

    def draw(self, image, state, floor_y, palette_variant=1, piece=None):
        art = self._art(state)
        if state.actor_type == 10 and art is not self.flame:
            return  # FlameSword.rsrc is not imported.
        if art is self.flame:
            art.draw(image, state, floor_y, palette_variant, piece)
        elif art is self.clones:
            return art.draw(image, state, floor_y)
        else:
            return art.draw(image, state, floor_y, palette_variant)
        return None

    def bounds(self, state, floor_y, piece=None):
        art = self._art(state)
        return art.bounds(state, floor_y, piece) if art is self.flame else art.bounds(state, floor_y)

    def collision_bounds(self, state, floor_y, sword_drawn):
        return self._art(state).collision_bounds(state, floor_y, sword_drawn)


class _CurrentFrames:
    def __init__(self, artwork):
        self.artwork = artwork

    def __getitem__(self, index):
        return self.artwork.frames[index]

    def __len__(self):
        return len(self.artwork.frames)


class HealthArtwork:
    def __init__(self, kid, palette, base):
        # DrawKidMeter/DrawOppMeter: shape indices 300/299 and 298/297.
        self.icons = {
            index: decode_shap(kid["SHAP"][base + index]["data"], palette)
            for index in range(297, 301)
        }

    def draw(self, viewport, encounter, show_opponent=True, *, player_life=None):
        """Return the meters actually shown, including a possible half bottle."""
        life = encounter.player.life if player_life is None else player_life
        capacity = encounter.player.max_life
        opponent = encounter.health_opponent() if show_opponent else None
        halves = 0
        if opponent is not None:
            # Heads store half-bottle points (3:4bc8-4bea/4c3a-4c60).
            halves = opponent.life if opponent.state.actor_type in (7, 8) else 2 * opponent.life
        self.draw_bottles(viewport, encounter.world_frame, life, capacity, halves)
        # A temporary or development value can exceed the number of slots.
        return max(0, min(life, capacity)), capacity, max(0, halves)

    def draw_bottles(self, viewport, world_frame, life, capacity, halves):
        for index in range(capacity):
            full = index < life
            # CODE:2 5442-546c redraws only the final life, on the world clock.
            if index == 0 and life == 1:
                full = bool(world_frame & 1)
            icon = self.icons[300 if full else 299]
            # DrawKidMeter coordinates belong to the visible 510-pixel game,
            # which is centered inside the host's 512-pixel composition buffer.
            viewport.paste(icon, (ROOM_ORIGIN_X + 3 + index * 12, 368), icon)
        # DrawOppMeter draws current life only, unlike DrawKidMeter.
        full, half = divmod(halves, 2)
        for index in range(full + half):
            icon = self.icons[298 if index < full else 297]
            viewport.paste(icon, (ROOM_ORIGIN_X + 495 - index * 12, 368), icon)


class HitArtwork:
    def __init__(self, kid, palette, base, player_frames, guard_frames, *, serpent_art=None):
        # CODE:3 0x0bbc uses Kid shape index 218, not a rooftop water splash.
        self.sprite = decode_shap(kid["SHAP"][base + 218]["data"], palette)
        self.mirrored = ImageOps.mirror(self.sprite)
        self.player_frames = player_frames
        self.guard_frames = guard_frames
        # SetupHit3:0bc2-0bc4 selects palette16 (Kid), including the
        # serpent branch's Head-library shape127 at3:0c04-0c0a.
        self.serpent_sprite = (decode_shap(serpent_art.shapes[serpent_art.base + 127]['data'],
                                           palette) if serpent_art is not None else None)

    def draw(self, image, state, floor_y, *, serpent_opponent=False):
        from pop2.combat import actor_frame_index

        # SetupOpp 3:09b4–09c2 skips both floating head types. Their
        # wound mode stays live through the death sequence for CheckStab.
        if state.actor_type in (7, 8):
            return
        # SetupChar 0x07dc consumes state 10 on the first hurt/death pose.
        # Keep rendering that pose until its next animation tick, not per paint.
        # SetupOpp 3:0994-09ce also draws the first mode-9 tumble pose.
        tumble_hit = state.actor_type == 2 and state.animation_state == 9 and state.action == 213
        if state.animation_state != 10 and not tumble_hit and not state.hit_flash:
            return
        is_player = state.actor_type == 0
        record = (self.player_frames[state.action] if state.actor_type in (0, 6)
                  else self.guard_frames[actor_frame_index(state)])
        # 0x0ca4/0x0cb6 offset from the body's facing-relative draw anchor.
        dx, dy = (14, -30) if is_player else (11, -21)
        if is_player and serpent_opponent:
            # SetupHit 3:0c36-0c50 keeps the burst at the Prince's body Y.
            dy = 0
        sprite = self.mirrored if state.facing else self.sprite
        if state.actor_type == 11 and self.serpent_sprite is not None:
            # SetupHit3:0bec-0c0e: Head library, shape127, Y+7 and
            # AddCharX(-12), rather than the ordinary Kid burst218.
            dx, dy = -12, 7
            sprite = ImageOps.mirror(self.serpent_sprite) if state.facing else self.serpent_sprite
        anchor = record.offset_x + dx
        x = (state.target_x + anchor - sprite.width if state.facing
             else state.target_x - anchor)
        bottom = floor_y + state.current_y + record.offset_y + dy
        image.paste(sprite, (x, character_sprite_top(bottom, sprite.height)), sprite)
