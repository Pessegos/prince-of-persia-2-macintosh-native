"""Passive replay artwork. No fighter, room change or control sampling."""

from functools import cached_property
from struct import error as StructError

from PIL import Image, ImageChops, ImageOps

from pop2.animation_data import parse_aframe_records, shape_id_for_action
from pop2.caverns import cavern_clip_top, cavern_exit_clip, ruins_clip_right
from pop2.combat_art import HealthArtwork, sword_palette_for_level
from pop2.ghost_pose import HIDDEN, MIRROR, SECOND_SWORD, SHADOW, SWORD
from pop2.object_order import object_drawing_x
from pop2.render_opening import (ROOM_HEIGHT, ROOM_ORIGIN_X, ROOM_WIDTH, character_sprite_top,
                                 decode_ctbl, decode_shap, kid_palette_for_level)
from pop2.sequence_runtime import SequenceState


# A replay can refer to an attachment or room variant that is not present
# in the local artwork. Only the optional drawing uses this fallback.
DRAWING_ERRORS = (OSError, LookupError, ValueError, TypeError, StructError, StopIteration)


def tinted(sprite, style):
    """Keep the original silhouette and shading, including the edge pixels."""
    if style == 'original':
        return sprite
    dark, middle, light = (((88, 42, 16), (247, 164, 47), (255, 249, 167)) if style == 'gold' else
                           ((16, 49, 103), (64, 183, 249), (204, 255, 255)))
    alpha = sprite.getchannel('A')
    colour = ImageOps.colorize(sprite.convert('L'), dark, light, mid=middle, midpoint=110)
    colour.putalpha(alpha)
    return colour


def separation(bounds, player):
    """Fade on approach, giving the playable Prince the strongest silhouette."""
    if player is None:
        return 1.0
    x = abs((bounds[0] + bounds[2]) - (player[0] + player[2])) / 2
    y = abs(bounds[3] - player[3])
    return min(1.0, max(0.0, (max(x, y * .75) - 6) / 34))


class GhostArt:
    """A small cache of local shapes in the recorded level's palette."""

    def __init__(self, resources, kind):
        self.resources = resources
        self.kind = kind
        self.colours = kid_palette_for_level(resources.kid, kind)
        self.sword_colours = sword_palette_for_level(resources.prince, kind)
        self.attachments = {1: resources.attachment_frames}
        self.shapes = {}

    @cached_property
    def health_art(self):
        """Only legacy solo playback needs its own set of bottles."""
        return HealthArtwork(self.resources.kid, self.colours, self.resources.first_shape_id)

    def body(self, pose, style):
        r = self.resources
        shape = shape_id_for_action(r.frames, r.first_shape_id, pose.action)
        if shape not in r.kid['SHAP']:
            return None
        shadow = bool(pose.flags & SHADOW) and style == 'solid'
        key = 'body', shape, shadow, style
        if key not in self.shapes:
            colours = decode_ctbl(r.kid['CTBL'][2000]['data']) if shadow else self.colours
            image = decode_shap(r.kid['SHAP'][shape]['data'], colours)
            self.shapes[key] = image if style == 'solid' else tinted(image, style)
        sprite = self.shapes[key]
        if pose.height and sprite.height != pose.height:
            sprite = sprite.resize((sprite.width, pose.height), Image.Resampling.NEAREST)
        return ImageOps.mirror(sprite) if pose.flags & MIRROR else sprite

    def weapon(self, pose, style):
        r = self.resources
        which = 2 if pose.flags & SECOND_SWORD else 1
        if which not in self.attachments:
            self.attachments[which] = parse_aframe_records(r.kid['AFRM'][25201]['data'])
        kind, index, dx, dy = self.attachments[which][r.frames[pose.action].afrm_index]
        if kind not in (1, 3, 4, 5) or index < 0:
            return None
        key = 'attachment', which, kind, index, style
        if key not in self.shapes:
            if kind == 1:
                source, palette = r.prince, self.sword_colours
                base = int.from_bytes(r.prince['SHPL'][1200 if which == 2 else 1000]['data'][:2], 'big')
            elif kind == 3:
                from pop2.caverns import flask_assets

                source, palette = flask_assets()
                base = 3001
            else:
                source, base = r.kid, 4092 if kind == 4 else 4111
                palette = {i - 223: c for i, c in decode_ctbl(r.kid['CTBL'][4077]['data']).items()}
            if base + index not in source['SHAP']:
                return None
            sprite = decode_shap(source['SHAP'][base + index]['data'], palette)
            self.shapes[key] = sprite if style == 'solid' else tinted(sprite, style)
        sprite = self.shapes[key]
        return (ImageOps.mirror(sprite) if pose.flags & MIRROR else sprite), dx, dy

    def layer(self, pose, room, terrain, *, style='original', opacity=55, player=None):
        if pose.flags & HIDDEN:
            return None
        sprite = self.body(pose, style)
        if sprite is None:
            return None
        record = self.resources.frames[pose.action]
        facing = int(bool(pose.flags & MIRROR))
        left = pose.x - (sprite.width - record.offset_x if facing else record.offset_x)
        y = character_sprite_top(pose.bottom, sprite.height)
        bounds = left, y, left + sprite.width - 1, pose.bottom
        scale = opacity * separation(bounds, player) / 100
        if scale <= 0:
            return None
        x = left
        if self.kind in (1, 2, 3, 4) and not pose.flags & (SWORD | SHADOW):
            point = left + sprite.width * facing
            x += object_drawing_x(point) - point
            if self.kind == 1 and not facing and terrain is not None:
                x = terrain.desert_door_draw_x(pose.room, pose.row, pose.action, x)
        layer = Image.new('RGBA', (ROOM_WIDTH, ROOM_HEIGHT))
        layer.paste(sprite, (x, y))
        attachment = self.weapon(pose, style)
        sword = None
        if attachment:
            blade, dx, dy = attachment
            sx = left + sprite.width + dx - blade.width if facing else left - dx
            sy = y + sprite.height + dy - blade.height
            layer.paste(blade, (sx, sy), blade)
            sword = sx, sy, sx + blade.width - 1, sy + blade.height - 1
        # Ask only for a mask. Registering a ghost in the real actor list
        # would change gate clipping, draw order and the shadow's priority.
        state = SequenceState(pose.sequence, action=pose.action, target_x=pose.target_x,
                              current_y=pose.current_y, facing=facing, actor_type=int(bool(pose.flags & SHADOW)),
                              level_kind=self.kind,
                              animation_state=pose.animation_state)
        mask = room.actor_mask(pose.row, pose.bottom, state, bounds, record, attachment=sword)
        alpha = ImageChops.subtract(layer.getchannel('A'), mask)
        if self.kind == 5 and pose.room in (15, 18):
            alpha.paste(0, (0, 354 if pose.animation_state == 9 else 327, ROOM_WIDTH, ROOM_HEIGHT))
        elif self.kind == 1:
            alpha.paste(0, (0, 240, ROOM_WIDTH, ROOM_HEIGHT))
        elif self.kind in (2, 3, 4, 6):
            top = cavern_clip_top(terrain, pose.room, pose.row, state, bounds)
            right = ruins_clip_right(terrain, pose.room, pose.row, state, bounds) if self.kind == 4 else None
            clip = cavern_exit_clip(terrain, pose.room, pose.row, state, record)
            if clip:
                top, right = clip
            if top > 0:
                alpha.paste(0, (0, 0, ROOM_WIDTH, top))
            if right is not None:
                alpha.paste(0, (right, 0, ROOM_WIDTH, ROOM_HEIGHT))
        layer.putalpha(alpha.point(lambda value: round(value * scale)))
        return layer

    def overlay(self, viewport, pose, room, terrain, player, actors, style, opacity, flipped,
                *, origin=ROOM_ORIGIN_X):
        layer = self.layer(pose, room, terrain, style=style, opacity=opacity, player=player)
        box = layer.getbbox() if layer is not None else None
        if not box:
            return
        # Preserve every real actor, including the Shadow and an extended
        # sword. Only touch the ghost's small rectangle in the final picture.
        patch = layer.crop(box)
        alpha = patch.getchannel('A')
        for *_, actor in actors:
            alpha = ImageChops.subtract(alpha, actor.crop(box).getchannel('A'))
        patch.putalpha(alpha)
        y = ROOM_HEIGHT - box[3] if flipped else box[1]
        viewport.alpha_composite(ImageOps.flip(patch) if flipped else patch, (origin + box[0], y))
