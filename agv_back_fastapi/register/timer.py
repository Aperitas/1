"""
author:dlr123
date:2022年06月30日
"""
from models.user.users import Users
from models.car import Cars, CarStatus
from fastapi import FastAPI
from db.session import get_session
from sqlalchemy import or_
from sqlmodel import not_,and_
from datetime import datetime,timedelta
from core import settings
from core.logger import logger
from apscheduler.schedulers.background import BackgroundScheduler


def detectUserStatus() :
    with get_session() as session :
        time_delta = timedelta(hours=2)
        critical_datetime = datetime.now() - time_delta
        try :
            result = session.query(Users). \
                filter(and_(not_(Users.isAdmin),
                            Users.last_active_time <= critical_datetime,Users.isActive)). \
                update({'isActive' : False}
                       ,synchronize_session=False)
            session.commit()
            logger.info(f"共有{result}个用户状态被修改")
        except Exception as e :
            session.rollback()
            logger.error(f"用户状态信息消除失败,因为:{e}")


def markOfflineCars() :
    """ 离线判定：超过 CAR_OFFLINE_SECONDS 没有心跳的车 → status=0（关机）

    - 只看「空闲 / 工作中 / 暂停」，不动人工设置的「充电 / 故障」；
    - 车端重新上报时会自动从 0 恢复成「空闲」（见 /report/car_status）。
    """
    with get_session() as session :
        try :
            critical = datetime.now() - timedelta(seconds=int(settings.CAR_OFFLINE_SECONDS))
            changed = session.query(Cars).filter(
                or_(Cars.last_heartbeat.is_(None), Cars.last_heartbeat <= critical),
                Cars.status.in_([int(CarStatus.FREE), int(CarStatus.WORKING), int(CarStatus.PAUSE)]),
            ).update({'status' : CarStatus.INACTIVATE},synchronize_session=False)
            session.commit()
            if changed :
                logger.info(f"离线判定：{changed} 台车标记为「关机」")
        except Exception as e :
            session.rollback()
            logger.error(f"离线判定失败,因为:{e}")


def register_timer(app: FastAPI) :
    sche = BackgroundScheduler()
    sche.add_job(detectUserStatus,next_run_time=datetime.now(),trigger='interval',hours=2,id="detectUserStatus")
    # 车辆离线判定：启动 10 秒后先扫一次（清历史脏数据），之后按配置间隔轮询
    sche.add_job(markOfflineCars,
                 next_run_time=datetime.now() + timedelta(seconds=10),
                 trigger='interval',
                 seconds=int(settings.CAR_OFFLINE_SCAN_SECONDS),
                 id="markOfflineCars")
    app.state.sche = sche
    # register_timer 函数内部追加这一行
    sche.start()

