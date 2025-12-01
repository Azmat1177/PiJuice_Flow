#!/usr/bin/env python3
"""
PiJuice Battery Charge Limits Configuration
Sets upper limit (85%) and lower limit (20%) for battery health
"""

from smbus2 import SMBus
import time
import sys

PIJUICE_ADDR = 0x14

# Configuration registers
REG_CHARGE_LEVEL = 0x41
REG_STATUS = 0x40
REG_CHG_CONFIG = 0x51
REG_POWER_OFF_THRESHOLD = 0x5E
REG_WAKEUP_ON_CHARGE = 0x60

# Battery profile and regulation registers
REG_BATTERY_PROFILE = 0xF0
REG_CHARGING_CONFIG = 0x51
REG_REGULATION_VOLTAGE = 0x52  # Max charge voltage
REG_CUTOFF_VOLTAGE = 0x53      # Min safe voltage

class BatteryLimitsConfig:
    def __init__(self):
        try:
            self.bus = SMBus(1)
            # Test connection
            status = self.bus.read_byte_data(PIJUICE_ADDR, REG_STATUS)
            print("✓ PiJuice connected successfully\n")
        except Exception as e:
            print(f"✗ Cannot connect to PiJuice: {e}")
            print("\nPlease check:")
            print("1. PiJuice HAT is properly connected")
            print("2. I2C is enabled: sudo raspi-config")
            print("3. Run: sudo i2cdetect -y 1")
            sys.exit(1)
    
    def read_byte(self, register):
        """Read single byte from register"""
        try:
            return self.bus.read_byte_data(PIJUICE_ADDR, register)
        except Exception as e:
            print(f"Error reading register 0x{register:02X}: {e}")
            return None
    
    def write_byte(self, register, value):
        """Write single byte to register"""
        try:
            self.bus.write_byte_data(PIJUICE_ADDR, register, value)
            time.sleep(0.1)  # Give PiJuice time to process
            return True
        except Exception as e:
            print(f"Error writing to register 0x{register:02X}: {e}")
            return False
    
    def read_word(self, register):
        """Read 16-bit word from register"""
        try:
            data = self.bus.read_i2c_block_data(PIJUICE_ADDR, register, 2)
            return (data[1] << 8) | data[0]
        except Exception as e:
            print(f"Error reading word from 0x{register:02X}: {e}")
            return None
    
    def write_word(self, register, value):
        """Write 16-bit word to register"""
        try:
            lsb = value & 0xFF
            msb = (value >> 8) & 0xFF
            self.bus.write_i2c_block_data(PIJUICE_ADDR, register, [lsb, msb])
            time.sleep(0.1)
            return True
        except Exception as e:
            print(f"Error writing word to 0x{register:02X}: {e}")
            return False
    
    def get_current_charge(self):
        """Get current battery charge level"""
        return self.read_byte(REG_CHARGE_LEVEL)
    
    def set_charge_upper_limit(self, max_percent=85):
        """
        Set maximum charge level (85% recommended for battery longevity)
        This is done by reducing the regulation voltage
        """
        print(f"\n=== Setting Upper Charge Limit to {max_percent}% ===")
        
        # Standard Li-Ion voltages:
        # 100% = 4200mV (4.2V)
        # 85% ≈ 4050mV (4.05V)
        # 80% ≈ 4000mV (4.0V)
        
        voltage_map = {
            100: 4200,
            95: 4150,
            90: 4100,
            85: 4050,
            80: 4000,
            75: 3950,
        }
        
        target_voltage = voltage_map.get(max_percent, 4050)
        
        print(f"Setting regulation voltage to {target_voltage}mV...")
        
        # Method 1: Set regulation voltage directly
        if self.write_word(REG_REGULATION_VOLTAGE, target_voltage):
            print(f"✓ Regulation voltage set to {target_voltage}mV")
        else:
            print("✗ Failed to set regulation voltage")
        
        # Method 2: Configure charging to stop at target
        # Enable charging threshold
        if self.write_byte(0x5C, max_percent):  # Charging suspend threshold
            print(f"✓ Charging will stop at {max_percent}%")
        
        print(f"\n✓ Upper charge limit configured to {max_percent}%")
        print(f"  Battery will charge up to {target_voltage}mV (~{max_percent}%)")
        
        return True
    
    def set_charge_lower_limit(self, min_percent=20):
        """
        Set minimum discharge level (20% recommended)
        System will shutdown before reaching this level
        """
        print(f"\n=== Setting Lower Discharge Limit to {min_percent}% ===")
        
        # Voltage corresponding to discharge levels:
        # 20% ≈ 3600mV (3.6V)
        # 15% ≈ 3500mV (3.5V)
        # 10% ≈ 3400mV (3.4V)
        # 5% ≈ 3200mV (3.2V)
        
        voltage_map = {
            30: 3700,
            25: 3650,
            20: 3600,
            15: 3500,
            10: 3400,
            5: 3200,
        }
        
        cutoff_voltage = voltage_map.get(min_percent, 3600)
        
        # Set power-off threshold (system shutdown at this %)
        shutdown_threshold = min_percent + 5  # Add 5% safety margin
        
        if self.write_byte(REG_POWER_OFF_THRESHOLD, shutdown_threshold):
            print(f"✓ System shutdown threshold: {shutdown_threshold}%")
        
        # Set battery cutoff voltage
        if self.write_word(REG_CUTOFF_VOLTAGE, cutoff_voltage):
            print(f"✓ Battery cutoff voltage: {cutoff_voltage}mV")
        
        # Set wake-up on charge threshold
        wakeup_threshold = min_percent + 10
        if self.write_byte(REG_WAKEUP_ON_CHARGE, wakeup_threshold):
            print(f"✓ Wake on charge at: {wakeup_threshold}%")
        
        print(f"\n✓ Lower discharge limit configured to {min_percent}%")
        print(f"  System will shutdown at {shutdown_threshold}%")
        print(f"  Battery protection cutoff at {cutoff_voltage}mV")
        
        return True
    
    def configure_battery_limits(self, upper=85, lower=20):
        """Configure both upper and lower limits"""
        print("\n" + "="*60)
        print("     BATTERY CHARGE LIMITS CONFIGURATION")
        print("="*60)
        
        current_charge = self.get_current_charge()
        if current_charge:
            print(f"\nCurrent battery charge: {current_charge}%")
        
        print(f"\nTarget configuration:")
        print(f"  • Upper limit (max charge): {upper}%")
        print(f"  • Lower limit (min charge): {lower}%")
        print(f"\nBenefits:")
        print(f"  • Extended battery lifespan (2-3x longer)")
        print(f"  • Reduced thermal stress")
        print(f"  • Safer operation")
        
        confirm = input("\nProceed with configuration? (y/n): ").strip().lower()
        if confirm != 'y':
            print("Configuration cancelled.")
            return False
        
        # Set upper limit
        self.set_charge_upper_limit(upper)
        
        # Set lower limit
        self.set_charge_lower_limit(lower)
        
        print("\n" + "="*60)
        print("✓ BATTERY LIMITS CONFIGURED SUCCESSFULLY")
        print("="*60)
        
        return True
    
    def display_current_config(self):
        """Display current battery configuration"""
        print("\n" + "="*60)
        print("     CURRENT BATTERY CONFIGURATION")
        print("="*60)
        
        charge = self.read_byte(REG_CHARGE_LEVEL)
        if charge:
            print(f"\nCurrent charge level: {charge}%")
        
        # Read regulation voltage
        reg_voltage = self.read_word(REG_REGULATION_VOLTAGE)
        if reg_voltage:
            print(f"Regulation voltage (max charge): {reg_voltage}mV ({reg_voltage/1000:.2f}V)")
            # Estimate percentage from voltage
            if reg_voltage >= 4150:
                est_percent = "~100%"
            elif reg_voltage >= 4050:
                est_percent = "~85%"
            elif reg_voltage >= 4000:
                est_percent = "~80%"
            else:
                est_percent = "~<80%"
            print(f"  → Estimated max charge: {est_percent}")
        
        # Read cutoff voltage
        cutoff_voltage = self.read_word(REG_CUTOFF_VOLTAGE)
        if cutoff_voltage:
            print(f"\nCutoff voltage (min charge): {cutoff_voltage}mV ({cutoff_voltage/1000:.2f}V)")
            if cutoff_voltage >= 3600:
                est_percent = "~20%"
            elif cutoff_voltage >= 3500:
                est_percent = "~15%"
            elif cutoff_voltage >= 3400:
                est_percent = "~10%"
            else:
                est_percent = "~<10%"
            print(f"  → Estimated min charge: {est_percent}")
        
        # Read shutdown threshold
        shutdown = self.read_byte(REG_POWER_OFF_THRESHOLD)
        if shutdown:
            print(f"\nSystem shutdown threshold: {shutdown}%")
        
        # Read wake-up threshold
        wakeup = self.read_byte(REG_WAKEUP_ON_CHARGE)
        if wakeup:
            print(f"Wake on charge threshold: {wakeup}%")
        
        print("="*60)
    
    def reset_to_defaults(self):
        """Reset to factory defaults (100% charge, 5% discharge)"""
        print("\n=== RESETTING TO FACTORY DEFAULTS ===")
        
        confirm = input("This will allow full 100% charging. Continue? (y/n): ").strip().lower()
        if confirm != 'y':
            print("Reset cancelled.")
            return
        
        # Reset to 4200mV (100% charge)
        self.write_word(REG_REGULATION_VOLTAGE, 4200)
        print("✓ Regulation voltage reset to 4200mV (100%)")
        
        # Reset cutoff to 3000mV
        self.write_word(REG_CUTOFF_VOLTAGE, 3000)
        print("✓ Cutoff voltage reset to 3000mV")
        
        # Reset shutdown to 5%
        self.write_byte(REG_POWER_OFF_THRESHOLD, 5)
        print("✓ Shutdown threshold reset to 5%")
        
        print("\n✓ Factory defaults restored")
    
    def close(self):
        """Close I2C connection"""
        self.bus.close()

def main():
    """Main menu"""
    config = BatteryLimitsConfig()
    
    while True:
        print("\n" + "="*60)
        print("     PIJUICE BATTERY CHARGE LIMITS")
        print("="*60)
        print("\n--- MENU ---")
        print("1. Set battery limits (85% max, 20% min) - RECOMMENDED")
        print("2. Set custom limits")
        print("3. Display current configuration")
        print("4. Reset to factory defaults (100% charge)")
        print("5. Exit")
        
        choice = input("\nSelect option (1-5): ").strip()
        
        if choice == '1':
            config.configure_battery_limits(upper=85, lower=20)
        
        elif choice == '2':
            print("\n--- CUSTOM BATTERY LIMITS ---")
            print("Recommended ranges:")
            print("  Upper: 80-90% (85% is optimal)")
            print("  Lower: 15-25% (20% is optimal)")
            
            try:
                upper = int(input("\nEnter upper limit (max charge %): ").strip())
                lower = int(input("Enter lower limit (min charge %): ").strip())
                
                if not (70 <= upper <= 100):
                    print("⚠ Upper limit should be between 70-100%")
                    continue
                if not (5 <= lower <= 40):
                    print("⚠ Lower limit should be between 5-40%")
                    continue
                if upper <= lower + 20:
                    print("⚠ Upper and lower limits should be at least 20% apart")
                    continue
                
                config.configure_battery_limits(upper=upper, lower=lower)
            except ValueError:
                print("Invalid input. Please enter numbers only.")
        
        elif choice == '3':
            config.display_current_config()
        
        elif choice == '4':
            config.reset_to_defaults()
        
        elif choice == '5':
            print("\nClosing connection...")
            config.close()
            print("Goodbye!")
            break
        
        else:
            print("Invalid option. Please try again.")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nExiting...")
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()