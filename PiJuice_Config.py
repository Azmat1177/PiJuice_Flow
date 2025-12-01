#!/usr/bin/env python3
"""
Simple PiJuice Configuration using direct I2C
No pijuice library required - only smbus2
"""

from smbus2 import SMBus
import time
import sys

# PiJuice I2C address
PIJUICE_ADDR = 0x14

# Register addresses
REG_CHARGE_LEVEL = 0x41
REG_VOLTAGE_LSB = 0x42
REG_VOLTAGE_MSB = 0x43
REG_CURRENT_LSB = 0x44
REG_CURRENT_MSB = 0x45
REG_TEMPERATURE = 0x47
REG_STATUS = 0x40
REG_BATTERY_PROFILE = 0xF0

class SimplePiJuice:
    def __init__(self):
        try:
            self.bus = SMBus(1)
            # Test connection
            self.bus.read_byte_data(PIJUICE_ADDR, REG_STATUS)
            print("✓ PiJuice connected successfully\n")
        except Exception as e:
            print(f"✗ Cannot connect to PiJuice: {e}")
            print("\nTroubleshooting:")
            print("1. Check I2C is enabled: sudo raspi-config")
            print("2. Check device: sudo i2cdetect -y 1")
            print("3. Verify PiJuice HAT is properly seated")
            sys.exit(1)
    
    def read_word(self, reg_lsb):
        """Read 16-bit value from two registers"""
        try:
            lsb = self.bus.read_byte_data(PIJUICE_ADDR, reg_lsb)
            msb = self.bus.read_byte_data(PIJUICE_ADDR, reg_lsb + 1)
            value = (msb << 8) | lsb
            # Handle signed values for current
            if value > 32767:
                value -= 65536
            return value
        except:
            return None
    
    def read_voltage_special(self):
        """Read voltage with proper PiJuice protocol"""
        try:
            # Read LSB and MSB separately with proper addressing
            lsb = self.bus.read_byte_data(PIJUICE_ADDR, REG_VOLTAGE_LSB)
            msb = self.bus.read_byte_data(PIJUICE_ADDR, REG_VOLTAGE_MSB)
            # Combine bytes (MSB first)
            voltage = (msb << 8) | lsb
            return voltage
        except:
            return None
    
    def get_charge_level(self):
        """Get battery charge percentage"""
        try:
            return self.bus.read_byte_data(PIJUICE_ADDR, REG_CHARGE_LEVEL)
        except:
            return None
    
    def get_voltage(self):
        """Get battery voltage in mV"""
        try:
            return self.read_word(REG_VOLTAGE_LSB)
        except:
            return None
    
    def get_current(self):
        """Get battery current in mA"""
        try:
            return self.read_word(REG_CURRENT_LSB)
        except:
            return None
    
    def get_temperature(self):
        """Get battery temperature in °C"""
        try:
            temp = self.bus.read_byte_data(PIJUICE_ADDR, REG_TEMPERATURE)
            # Convert from signed byte
            if temp > 127:
                temp -= 256
            return temp
        except:
            return None
    
    def get_status(self):
        """Get power status"""
        try:
            status = self.bus.read_byte_data(PIJUICE_ADDR, REG_STATUS)
            
            # Parse status byte
            power_input = (status >> 5) & 0x03
            power_states = ["NOT_PRESENT", "BAD", "WEAK", "PRESENT"]
            
            battery_status = (status >> 2) & 0x07
            battery_states = ["NORMAL", "CHARGING_FROM_IN", "CHARGING_FROM_5V_IO", 
                            "NOT_PRESENT", "INVALID", "INVALID", "INVALID", "INVALID"]
            
            return {
                'power_input': power_states[power_input],
                'battery': battery_states[battery_status]
            }
        except:
            return None
    
    def set_battery_profile(self, profile_id):
        """
        Set battery profile
        Profile IDs:
        0 = BP7X_1820 (Recommended for Pi 4B)
        1 = BP6X_1400
        2 = SNN5843_2300
        """
        try:
            self.bus.write_byte_data(PIJUICE_ADDR, REG_BATTERY_PROFILE, profile_id)
            print(f"✓ Battery profile set to ID: {profile_id}")
            return True
        except Exception as e:
            print(f"✗ Failed to set battery profile: {e}")
            return False
    
    def close(self):
        """Close I2C bus"""
        self.bus.close()

def display_status(pj):
    """Display current battery status"""
    print("="*50)
    print("           BATTERY STATUS")
    print("="*50)
    
    charge = pj.get_charge_level()
    voltage = pj.get_voltage()
    current = pj.get_current()
    temp = pj.get_temperature()
    status = pj.get_status()
    
    if charge is not None:
        # Create visual battery indicator
        bars = int(charge / 10)
        battery_bar = "█" * bars + "░" * (10 - bars)
        print(f"Charge Level:    {charge:3d}% [{battery_bar}]")
    else:
        print("Charge Level:    ERROR")
    
    if voltage is not None:
        print(f"Battery Voltage: {voltage:4d} mV ({voltage/1000:.2f}V)")
        
        # Voltage status indicator
        if voltage > 4100:
            voltage_status = "Fully Charged"
        elif voltage > 3700:
            voltage_status = "Good"
        elif voltage > 3400:
            voltage_status = "Medium"
        elif voltage > 3200:
            voltage_status = "Low"
        else:
            voltage_status = "Critical"
        print(f"                 Status: {voltage_status}")
    
    if current is not None:
        if current > 0:
            print(f"Battery Current: +{current:4d} mA (Charging)")
        elif current < 0:
            print(f"Battery Current: {current:4d} mA (Discharging)")
        else:
            print(f"Battery Current: {current:4d} mA (Idle)")
    
    if temp is not None:
        print(f"Temperature:     {temp:3d}°C")
        if temp > 45:
            print("                 ⚠ WARNING: High temperature!")
    
    if status:
        print(f"\nPower Input:     {status['power_input']}")
        print(f"Battery Status:  {status['battery']}")
    
    print("="*50)

def monitor_battery(pj, duration=60):
    """Monitor battery in real-time"""
    print(f"\nMonitoring battery for {duration} seconds...")
    print("Press Ctrl+C to stop\n")
    
    try:
        start_time = time.time()
        while time.time() - start_time < duration:
            charge = pj.get_charge_level()
            voltage = pj.get_voltage()
            current = pj.get_current()
            
            if all(x is not None for x in [charge, voltage, current]):
                # Determine charge/discharge symbol
                if current > 0:
                    symbol = "⚡"
                elif current < 0:
                    symbol = "🔋"
                else:
                    symbol = "⏸"
                
                status_line = (f"{symbol} {charge:3d}% | "
                             f"{voltage:4d}mV | "
                             f"{current:+5d}mA")
                print(f"\r{status_line}", end='', flush=True)
            
            time.sleep(2)
        print("\n")
    except KeyboardInterrupt:
        print("\n\nMonitoring stopped\n")

def main_menu():
    """Interactive menu"""
    pj = SimplePiJuice()
    
    print("\n" + "="*50)
    print("        PiJuice Configuration Tool")
    print("       (Direct I2C Communication)")
    print("="*50)
    
    while True:
        print("\n--- MENU ---")
        print("1. Display battery status")
        print("2. Monitor battery (real-time)")
        print("3. Set battery profile")
        print("4. Recommended settings for Pi 4B")
        print("5. Exit")
        
        choice = input("\nSelect option (1-5): ").strip()
        
        if choice == '1':
            display_status(pj)
        
        elif choice == '2':
            duration = input("Monitor duration in seconds (default 60): ").strip()
            duration = int(duration) if duration.isdigit() else 60
            monitor_battery(pj, duration)
        
        elif choice == '3':
            print("\nAvailable Battery Profiles:")
            print("0. BP7X_1820  (1820mAh) - Recommended for Pi 4B")
            print("1. BP6X_1400  (1400mAh)")
            print("2. SNN5843_2300 (2300mAh)")
            
            profile = input("\nSelect profile (0-2): ").strip()
            if profile.isdigit() and 0 <= int(profile) <= 2:
                pj.set_battery_profile(int(profile))
            else:
                print("Invalid selection")
        
        elif choice == '4':
            print("\n=== APPLYING RECOMMENDED SETTINGS ===")
            print("Setting battery profile to BP7X_1820...")
            pj.set_battery_profile(0)
            print("\n✓ Configuration complete!")
            print("\nRecommended voltage limits:")
            print("  • Maximum (full): 4.18V")
            print("  • Nominal: 3.7V")
            print("  • Minimum (cutoff): 3.0V")
            print("  • Auto-shutdown: ~15% (3.2V)")
        
        elif choice == '5':
            print("\nClosing connection...")
            pj.close()
            print("Goodbye!")
            break
        
        else:
            print("Invalid option. Please try again.")

if __name__ == "__main__":
    try:
        main_menu()
    except KeyboardInterrupt:
        print("\n\nExiting...")
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()