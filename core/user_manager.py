from ds.hashMap import HashMap
from core.models import User, DriverProfile

class UserManager:
    def __init__(self, initial_capacity: int = 16):
        self.users = HashMap(initial_capacity)
        self._next_user_id = 1

    def register_user(self, cnic, name: str, phone: str, user_id: int | None = None) -> User:
        if user_id is None:
            user_id = self._next_user_id
        user = User(user_id, cnic, name, phone)
        self._next_user_id = max(self._next_user_id, user_id + 1)
        self.users.insert(user.user_id, user)
        return user

    def register_driver(self, user_id, driver_license_no: str, vehicle: str, license_plate: str, capacity: int):
        driverprofile = DriverProfile(driver_license_no , vehicle, license_plate, capacity)
        driver = self.get_user(user_id)
        if isinstance(driver,User):
            driver.set_driver_profile(driverprofile)
            return driver
        else: return None

    def get_user(self, user_id: int) -> User | None:
        return self.users.search(user_id)