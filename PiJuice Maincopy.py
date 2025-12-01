import time
import json
import requests
from datetime import datetime, timezone
from pijuice import PiJuice

# Configuration
BLOCKCHAIN_API_URL = "http://localhost:3000/api/iot/data"
SENSOR_ID = "pijuice-rpi-solar-001"
INTERVAL_SECONDS = 60

# Initialize PiJuice
pj = PiJuice(1, 0x14)

# Track previous charge level
previous_charge = None

def get_pijuice_data():
    """Read all relevant PiJuice battery data"""
    global previous_charge
    
    try:
        # Get battery status
        charge_level = pj.status.GetChargeLevel()
        battery_status = pj.status.GetStatus()
        battery_voltage = pj.status.GetBatteryVoltage()
        battery_current = pj.status.GetBatteryCurrent()
        battery_temp = pj.status.GetBatteryTemperature()
        io_voltage = pj.status.GetIoVoltage()
        io_current = pj.status.GetIoCurrent()
        
        data = {
            "charge_level_percent": charge_level.get('data', 0) if charge_level.get('error') == 'NO_ERROR' else None,
            "battery_status": battery_status.get('data', {}).get('battery', 'UNKNOWN') if battery_status.get('error') == 'NO_ERROR' else None,
            "power_input": battery_status.get('data', {}).get('powerInput', 'UNKNOWN') if battery_status.get('error') == 'NO_ERROR' else None,
            "battery_voltage_mv": battery_voltage.get('data', 0) if battery_voltage.get('error') == 'NO_ERROR' else None,
            "battery_current_ma": battery_current.get('data', 0) if battery_current.get('error') == 'NO_ERROR' else None,
            "battery_temp_c": battery_temp.get('data', 0) if battery_temp.get('error') == 'NO_ERROR' else None,
            "io_voltage_mv": io_voltage.get('data', 0) if io_voltage.get('error') == 'NO_ERROR' else None,
            "io_current_ma": io_current.get('data', 0) if io_current.get('error') == 'NO_ERROR' else None,
        }
        
        # Determine charging state
        battery_stat = data.get("battery_status", "UNKNOWN")
        power_in = data.get("power_input", "UNKNOWN")
        current = data.get("battery_current_ma", 0)
        charge_level_val = data.get("charge_level_percent", 0)
        
        # Check actual charge level change (most reliable)
        if previous_charge is not None:
            if charge_level_val > previous_charge:
                data["charging_state"] = "CHARGING"
            elif charge_level_val < previous_charge:
                data["charging_state"] = "DISCHARGING"
            else:
                # No change, check other indicators
                if power_in == "NOT_PRESENT" or power_in == "BAD":
                    data["charging_state"] = "DISCHARGING"
                elif battery_stat == "CHARGING_FROM_IN" or battery_stat == "CHARGING_FROM_5V_IO":
                    data["charging_state"] = "CHARGING"
                elif current < -50:
                    data["charging_state"] = "DISCHARGING"
                elif current > 50:
                    data["charging_state"] = "CHARGING"
                else:
                    data["charging_state"] = "IDLE"
        else:
            # First reading
            if battery_stat == "CHARGING_FROM_IN" or battery_stat == "CHARGING_FROM_5V_IO":
                data["charging_state"] = "CHARGING"
            elif power_in == "NOT_PRESENT" or power_in == "BAD":
                data["charging_state"] = "DISCHARGING"
            elif current > 50:
                data["charging_state"] = "CHARGING"
            elif current < -50:
                data["charging_state"] = "DISCHARGING"
            else:
                data["charging_state"] = "IDLE"
        
        previous_charge = charge_level_val
        return data
        
    except Exception as e:
        print(f"Error reading PiJuice data: {e}")
        return None

def submit_to_blockchain(sensor_id, data):
    """Submit sensor data to blockchain via REST API"""
    try:
        payload = {
            "sensorId": sensor_id,
            "data": data,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        response = requests.post(
            BLOCKCHAIN_API_URL,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=10
        )
        
        if response.status_code in [200, 201]:
            result = response.json()
            print(f"Data submitted successfully!")
            print(f"   Transaction: {result.get('data', {}).get('transactionHash', 'N/A')}")
            print(f"   Block: {result.get('data', {}).get('blockNumber', 'N/A')}")
            return True
        else:
            print(f"Error: HTTP {response.status_code}")
            print(f"   Response: {response.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"Network error: {e}")
        return False
    except Exception as e:
        print(f"Unexpected error: {e}")
        return False

def main():
    """Main loop: read PiJuice data and submit to blockchain"""
    print("=" * 60)
    print("PiJuice Blockchain Logger Started")
    print(f"Sensor ID: {SENSOR_ID}")
    print(f"API URL: {BLOCKCHAIN_API_URL}")
    print(f"Interval: {INTERVAL_SECONDS} seconds")
    print("=" * 60)
    
    while True:
        try:
            print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Reading PiJuice data...")
            
            data = get_pijuice_data()
            
            if data:
                print(f"   Charge: {data.get('charge_level_percent')}%")
                print(f"   Battery Status: {data.get('battery_status')}")
                print(f"   Power Input: {data.get('power_input')}")
                print(f"   State: {data.get('charging_state')}")
                print(f"   Voltage: {data.get('battery_voltage_mv')} mV")
                print(f"   Current: {data.get('battery_current_ma')} mA")
                print(f"   Temperature: {data.get('battery_temp_c')}°C")
                
                submit_to_blockchain(SENSOR_ID, data)
            else:
                print("Failed to read PiJuice data")
            
            print(f"   Waiting {INTERVAL_SECONDS} seconds until next reading...")
            time.sleep(INTERVAL_SECONDS)
            
        except KeyboardInterrupt:
            print("\n\nLogger stopped by user")
            break
        except Exception as e:
            print(f"Unexpected error in main loop: {e}")
            time.sleep(INTERVAL_SECONDS)

if __name__ == "__main__":
    main()