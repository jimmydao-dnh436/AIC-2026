"""Domain-wide constants shared by services and handlers."""

# Frame rate assumed when a keyframe document carries no explicit "fps" field.
# Kept as an int so JSON responses that echo it still render "25", not "25.0";
# call sites that previously used 25.0 wrap it in float().
DEFAULT_FPS = 25
