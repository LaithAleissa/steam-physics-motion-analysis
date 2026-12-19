class Calibration:
    def __init__(self):
        self.scale = 1.0         # meters per pixel
        self.origin_x = 0.0      # origin x in pixels
        self.origin_y = 0.0      # origin y in pixels
        
        self.is_ruler_calibrated = False
        self.is_origin_calibrated = False
        
    def set_ruler(self, pixel_length: float, physical_meters: float):
        if pixel_length > 0:
            self.scale = physical_meters / pixel_length
            self.is_ruler_calibrated = True
            
    def set_origin(self, xc: float, yc: float):
        self.origin_x = xc
        self.origin_y = yc
        self.is_origin_calibrated = True
        
    def to_physical(self, x_pixel: float, y_pixel: float):
        """
        Transforms pixel coordinates to physical Cartesian coordinates in meters.
        x goes right, y goes up.
        """
        x_m = (x_pixel - self.origin_x) * self.scale
        y_m = (self.origin_y - y_pixel) * self.scale # Inverting y so standard upwards is positive
        return x_m, y_m
        
    def to_pixel(self, x_m: float, y_m: float):
        """
        Converts physical meters back to screen pixel coordinates.
        """
        x_pixel = (x_m / self.scale) + self.origin_x
        y_pixel = self.origin_y - (y_m / self.scale)
        return x_pixel, y_pixel
